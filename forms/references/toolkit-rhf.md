# Toolkit reference — react-hook-form + Zod backend

The files of `lib/forms/` when `meta.json#stack.forms = "react-hook-form"`. The **consumer-facing API is identical** to the TanStack backend — same hook names, same `<FormProvider>` / `<FormField>` / `<FormActions>` / `mapFormError`. Only the implementation differs. `messages.ts` and `focusFirstInvalid.ts` are shared with the other backend: `toolkit-shared.md`.

Verified on 2026-12-31 with `react-hook-form` 7.94.0, `@hookform/resolvers` 7.1.2, `zod` 4.6.7 and Next 16.5.3, on the same two apps as `toolkit-tanstack.md`: `tsc`, `next build` and the forms used in a browser.

Dependencies:
- `react-hook-form` ^7
- `@hookform/resolvers` ^7
- `zod` ^4
- shadcn `Field` component installed
- a toast primitive mounted at the root layout — a `components/ui/toast.tsx` with `toast.add`
  or `sonner`; `scaffold_lib_forms.py` rewrites the two `// forms:toast-*` lines of
  `mapFormError.ts` to match the one installed (see `toolkit-tanstack.md`).

---

## `lib/forms/index.ts`

```ts
export { useEditForm } from "./useEditForm";
export { useCreateForm } from "./useCreateForm";
export { FormProvider, useFormContext } from "./FormProvider";
export { FormField } from "./FormField";
export { FormActions } from "./FormActions";
export { focusFirstInvalid } from "./focusFirstInvalid";
export { mapFormError, type FormErrorContext } from "./mapFormError";
export { useFormMessages, type FormMessages } from "./messages";
```

---

## `lib/forms/FormProvider.tsx`

Wraps RHF's own `FormProvider`, so the consumer signature stays identical to the TanStack version.

```tsx
"use client";
import {
  FormProvider as RHFProvider,
  useFormContext as useRHFFormContext,
  type UseFormReturn,
} from "react-hook-form";
import { type ReactNode } from "react";

// RHF declares the form's values invariant, so `any` is the only type a shared context can hold.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnyRHFForm = UseFormReturn<any, any, any>;

/** What the hooks return: RHF's form, with a `handleSubmit()` that submits when called, as TanStack's does. */
export type ToolkitForm = Omit<AnyRHFForm, "handleSubmit"> & {
  handleSubmit: () => Promise<void>;
};

export function FormProvider({
  form,
  children,
}: {
  form: ToolkitForm;
  children: ReactNode;
}) {
  return <RHFProvider {...(form as unknown as AnyRHFForm)}>{children}</RHFProvider>;
}

export function useFormContext(): ToolkitForm {
  return useRHFFormContext() as unknown as ToolkitForm;
}
```

---

## `lib/forms/useToolkitForm.ts`

What the two hooks share: validation, the submit, the abort of an earlier one, the error routing, the
focus after a failed submit. Not exported from `index.ts`.

⚠️ RHF's `handleSubmit(onValid)` **returns** an event handler and submits nothing until that is called. Our
consumers call `form.handleSubmit()`, so the hook returns a new object whose `handleSubmit()` runs it. Never
assign over `form.handleSubmit`: RHF returns the same object on every render, and each render would wrap the
last wrapper and save once more.

```ts
"use client";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useForm, type DefaultValues, type FieldValues } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import type { z } from "zod";
import type { AnyRHFForm, ToolkitForm } from "./FormProvider";
import { focusFirstInvalid } from "./focusFirstInvalid";
import { mapFormError } from "./mapFormError";
import { useFormMessages } from "./messages";

export function useToolkitForm<T extends FieldValues>(opts: {
  schema: z.ZodType<unknown, T>;
  defaultValues: T;
  onValid: (value: T, ctx: { signal: AbortSignal; form: AnyRHFForm }) => Promise<void>;
}): ToolkitForm {
  const inFlight = useRef<AbortController | null>(null);
  const [failures, setFailures] = useState(0);
  const messages = useFormMessages();

  const form = useForm<T, unknown, T>({
    defaultValues: opts.defaultValues as DefaultValues<T>,
    // `raw`: the callback gets the form values, as on the TanStack side; the server parses them again.
    resolver: zodResolver(opts.schema, undefined, { raw: true }),
    mode: "onChange", // so an error goes away while the user corrects it
    // RHF focuses through a ref that `<FormField>` does not ask its consumers to pass.
    shouldFocusError: false,
  }) as unknown as AnyRHFForm;

  // After the commit, not in RHF's `onInvalid`: `aria-invalid` is not on the controls until then.
  const onFailure = useEffectEvent(() => focusFirstInvalid(messages));
  useEffect(() => {
    if (failures > 0) onFailure();
  }, [failures]);

  const submit = async (value: T): Promise<void> => {
    inFlight.current?.abort();
    const controller = new AbortController();
    inFlight.current = controller;
    try {
      await opts.onValid(value, { signal: controller.signal, form });
    } catch (err) {
      mapFormError(err, { form, messages });
      throw err; // re-throw so RHF marks the submit as failed
    } finally {
      if (inFlight.current === controller) inFlight.current = null;
    }
  };

  return {
    ...form,
    handleSubmit: async () => {
      let invalid = false;
      await form.handleSubmit(submit, () => {
        invalid = true;
      })();
      if (invalid) setFailures((n) => n + 1);
    },
  };
}
```

---

## `lib/forms/useEditForm.ts`

Manual save, dirty tracking (`formState.isDirty`), and the saved value as the new baseline.

```ts
"use client";
import type { FieldValues } from "react-hook-form";
import type { z } from "zod";
import type { ToolkitForm } from "./FormProvider";
import { useToolkitForm } from "./useToolkitForm";

export interface UseEditFormOptions<T extends FieldValues> {
  // Input = the form values; output is free, so transforms and coercions stay allowed.
  schema: z.ZodType<unknown, T>;
  defaultValues: T;
  save: (value: T, ctx: { signal: AbortSignal }) => Promise<T>;
}

export function useEditForm<T extends FieldValues>(opts: UseEditFormOptions<T>): ToolkitForm {
  return useToolkitForm<T>({
    schema: opts.schema,
    defaultValues: opts.defaultValues,
    onValid: async (value, { signal, form }) => {
      form.reset(await opts.save(value, { signal }));
    },
  });
}
```

---

## `lib/forms/useCreateForm.ts`

Same shape, no baseline reset; on success calls `onSuccess(result)`.

```ts
"use client";
import type { FieldValues } from "react-hook-form";
import type { z } from "zod";
import type { ToolkitForm } from "./FormProvider";
import { useToolkitForm } from "./useToolkitForm";

export interface UseCreateFormOptions<TInput extends FieldValues, TResult> {
  schema: z.ZodType<unknown, TInput>;
  defaultValues: TInput;
  submit: (value: TInput, ctx: { signal: AbortSignal }) => Promise<TResult>;
  onSuccess?: (result: TResult) => void;
}

export function useCreateForm<TInput extends FieldValues, TResult>(
  opts: UseCreateFormOptions<TInput, TResult>,
): ToolkitForm {
  return useToolkitForm<TInput>({
    schema: opts.schema,
    defaultValues: opts.defaultValues,
    onValid: async (value, { signal }) => {
      const result = await opts.submit(value, { signal });
      opts.onSuccess?.(result);
    },
  });
}
```

---

## `lib/forms/FormField.tsx`

Render-prop bridge over RHF's `Controller`, exposing the same shape as the TanStack `FormField` so consumer code stays identical.

```tsx
"use client";
import { type ReactNode } from "react";
import { Controller, useFormContext, useFormState } from "react-hook-form";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field";

export function FormField({
  name,
  label,
  description,
  children,
}: {
  name: string;
  label: string;
  description?: string;
  children: (field: {
    name: string;
    value: unknown;
    setValue: (v: unknown) => void;
    onBlur: () => void;
    touched: boolean;
    isValid: boolean;
    errors: string[];
    /** Spread onto the control as `aria-invalid`. Mirrors `:user-invalid`. */
    invalid: boolean;
    /** Spread onto the control as `aria-describedby`; `undefined` while valid. */
    describedBy: string | undefined;
  }) => ReactNode;
}) {
  const { control } = useFormContext();
  // Reactive, and form-wide: one submit attempt flips every field to invalid at once,
  // which is what the failed-submit announcement needs.
  const { submitCount } = useFormState({ control });
  const errorId = `${name}-error`;
  return (
    <Controller
      control={control as never}
      name={name as never}
      render={({ field, fieldState }) => {
        // `:user-invalid`, not `:invalid`: modified and left, or a submit was attempted.
        // `isTouched` alone is blur — it reports an error on a field tabbed straight through.
        const invalid =
          ((fieldState.isDirty && fieldState.isTouched) || submitCount > 0) &&
          !!fieldState.error;
        const shown = invalid && Boolean(fieldState.error?.message);
        return (
          <Field data-invalid={invalid}>
            <FieldLabel htmlFor={name}>{label}</FieldLabel>
            {children({
              name: field.name,
              value: field.value,
              setValue: field.onChange,
              onBlur: field.onBlur,
              touched: fieldState.isTouched,
              invalid,
              // Only while shown: `<FieldError>` is unmounted otherwise, and a permanent
              // reference is announced before the user has touched the field.
              describedBy: shown ? errorId : undefined,
              isValid: !fieldState.error,
              errors: fieldState.error?.message ? [fieldState.error.message] : [],
            })}
            {description && <FieldDescription>{description}</FieldDescription>}
            {/* `errors`, not children: a UI SDK `FieldError` shows children only when the browser's
                own validity fails, and the message stays invisible. `errors` shows in both kits. */}
            {shown && <FieldError id={errorId} errors={[{ message: fieldState.error?.message }]} />}
          </Field>
        );
      }}
    />
  );
}
```

---

## `lib/forms/FormActions.tsx`

Save + Reset row. RHF re-renders on `formState` changes; we use `useFormState` (the targeted subscription primitive) to avoid re-rendering on unrelated fields.

```tsx
"use client";
import { useFormState, useFormContext } from "react-hook-form";
import { Button } from "@/components/ui/button";

export function FormActions({
  submitLabel,
  submittingLabel,
  resetLabel = "Reset",
  requireDirty = true,
}: {
  submitLabel: string;
  submittingLabel: string;
  resetLabel?: string;
  requireDirty?: boolean;
}) {
  const form = useFormContext();
  // `isValid` is deliberately not read here: it is not a gate. See the `forms` skill,
  // §The Save button is not a validity light.
  const { isDirty, isSubmitting } = useFormState({ control: form.control });
  return (
    <div className="flex justify-end gap-2">
      <Button
        type="button"
        variant="ghost"
        disabled={!isDirty || isSubmitting}
        onClick={() => form.reset()}
      >
        {resetLabel}
      </Button>
      <Button
        type="submit"
        // Nothing to save, or a save in flight. An invalid form keeps an enabled button:
        // pressing it is how the user is told what is wrong.
        disabled={isSubmitting || (requireDirty && !isDirty)}
      >
        {isSubmitting ? submittingLabel : submitLabel}
      </Button>
    </div>
  );
}
```

---

## `lib/forms/mapFormError.ts`

Identical surface to the TanStack version; only the per-field setter changes — RHF uses `setError`.

```ts
"use client";
import type { AnyRHFForm } from "./FormProvider";
import type { FormMessages } from "./messages";
import { toast } from "@/components/ui/toast"; // forms:toast-import

export interface FormErrorContext {
  form: AnyRHFForm;
  messages: FormMessages;
}

function notifyError(message: string): void {
  toast.add({ title: message, type: "error" }); // forms:toast-call
}

class SessionExpiredError extends Error {}
class ForbiddenError extends Error {}
class ValidationProblem extends Error {
  errors: Record<string, string[]>;
  constructor(errors: Record<string, string[]>) {
    super("validation");
    this.errors = errors;
  }
}
class ServerProblem extends Error {
  detail: string;
  constructor(detail: string) {
    super(detail);
    this.detail = detail;
  }
}

export function mapFormError(err: unknown, { form, messages }: FormErrorContext): void {
  if (err instanceof SessionExpiredError) {
    // A full reload on purpose: it drops client state tied to the dead session.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/auth/refresh");
    return;
  }
  if (err instanceof ForbiddenError) {
    notifyError(messages.forbidden);
    return;
  }
  if (err instanceof ValidationProblem) {
    for (const [field, [message]] of Object.entries(err.errors)) {
      form.setError(field, { type: "server", message });
    }
    notifyError(messages.fields);
    return;
  }
  if (err instanceof ServerProblem) {
    notifyError(err.detail);
    return;
  }
  if (err instanceof TypeError) {
    notifyError(messages.network);
    return;
  }
  notifyError(messages.generic);
}
```

---

## Notes — TanStack vs RHF differences (internal only)

| Concern | TanStack Form | react-hook-form |
|---|---|---|
| Dirty tracking | `state.isDirty` (deep equal) | `formState.isDirty` (RHF tracks per field) |
| Baseline reset | `form.reset(savedValue)` | `form.reset(savedValue)` |
| Focus on a failed submit | `onSubmitInvalid` → `focusFirstInvalid()` | an effect after the commit → `focusFirstInvalid()` |
| Per-field error from server | `setFieldMeta` + `errorMap.onSubmit`: the field must be corrected before the next submit | `setError(field, { type: "server", message })`: a new submit clears it |
| Subscribe primitive | `form.Subscribe selector={...}` | `useFormState({ control })` |
| Field render prop | `<form.Field name>` | `<Controller name render={({field, fieldState})}>` |
| Validation trigger | Pass schema to `validators: { onChange }` | `zodResolver(schema)` + `mode: "onChange"` |

Consumer code (the components that import `useEditForm` / `useCreateForm` / `FormField` / `FormActions`) is **identical** across both backends. That's the contract.
