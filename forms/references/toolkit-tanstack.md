# Toolkit reference — TanStack Form + Zod backend

The files of `lib/forms/` when `meta.json#stack.forms = "tanstack-form"`. `messages.ts` and
`focusFirstInvalid.ts` are shared with the other backend: `toolkit-shared.md`.

Dependencies:
- `@tanstack/react-form` ^1
- `zod` ^4
- shadcn `Field` component installed
- a toast primitive mounted at the root layout — a `components/ui/toast.tsx` with `toast.add`
  (shadcn's **Base UI `Toast`**, the default for `--base base` since 2026-07, or a UI SDK registry's
  such as ui-agent's) or **`sonner`** (Radix / React Aria projects). A `toast.tsx` without
  `"use client"` is mounted from a client component (`design-md-to-app/references/theme-and-announcer.md`). `scaffold_lib_forms.py` detects which one is installed
  and rewrites the two `// forms:toast-*` lines of `mapFormError.ts` to match.

Verified on 2026-12-31 with `@tanstack/react-form` 1.33.6, `zod` 4.6.7 and Next 16.5.3, on two apps, one
with shadcn's Base UI components and one with ui-agent's (UI SDK): `tsc`, `next build` and the forms used in
a browser.
⚠️ A form has no `useStore` method: read its state with `useSelector(form.store, selector)`.
⚠️ Do **not** type the context as `AnyFormApi`: that is form-core's `FormApi<any…>` and has no
`Field` / `Subscribe` — those live on `ReactFormApi`, which `useForm` returns intersected with
`FormApi` as `ReactFormExtendedApi`. The toolkit exports `AnyReactFormApi` for this.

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

A thin React context wrapping the TanStack form instance so descendant `<FormField>` components can reach it without prop-drilling.

```tsx
"use client";
import { createContext, useContext, type ReactNode } from "react";
import type { ReactFormExtendedApi } from "@tanstack/react-form";

/**
 * Any form returned by `useForm`, React bindings included (`Field`, `Subscribe`).
 * Mirrors form-core's `AnyFormApi`, which drops them. The twelve generics are the
 * form data, the validators and the submit meta; TanStack declares them invariant,
 * so `any` is the only type a heterogeneous context can hold.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnyReactFormApi = ReactFormExtendedApi<any, any, any, any, any, any, any, any, any, any, any, any>;

const FormContext = createContext<AnyReactFormApi | null>(null);

export function FormProvider({
  form,
  children,
}: {
  form: AnyReactFormApi;
  children: ReactNode;
}) {
  return <FormContext.Provider value={form}>{children}</FormContext.Provider>;
}

export function useFormContext(): AnyReactFormApi {
  const ctx = useContext(FormContext);
  if (!ctx) throw new Error("useFormContext must be used inside <FormProvider>");
  return ctx;
}
```

---

## `lib/forms/useEditForm.ts`

Manual-save hook with dirty tracking + baseline reset on success. The `save` callback **must throw on failure**; errors flow through `mapFormError`.

```ts
"use client";
import { useRef } from "react";
import { useForm } from "@tanstack/react-form";
import type { z } from "zod";
import type { AnyReactFormApi } from "./FormProvider";
import { useFocusFirstInvalid } from "./focusFirstInvalid";
import { mapFormError } from "./mapFormError";
import { useFormMessages } from "./messages";

export interface UseEditFormOptions<T> {
  // Input = the form values (what TanStack validates); output is free, so
  // transforms and coercions stay allowed.
  schema: z.ZodType<unknown, T>;
  defaultValues: T;
  save: (value: T, ctx: { signal: AbortSignal }) => Promise<T>;
}

export function useEditForm<T>(opts: UseEditFormOptions<T>): AnyReactFormApi {
  // A ref, not a local: the controller must survive the re-renders between submits.
  const inFlight = useRef<AbortController | null>(null);
  const messages = useFormMessages();
  const focusInvalid = useFocusFirstInvalid(messages);

  return useForm({
    defaultValues: opts.defaultValues,
    // `onChange` alone. With `onBlur` too, each keeps its own error: the one written on blur outlives
    // the correction until the next blur, so Enter does not submit, and pressing Save makes the
    // message vanish and the button move from under the pointer before the click lands.
    // `<FormField>` already waits for the blur before it shows anything.
    validators: { onChange: opts.schema },
    onSubmit: async ({ value, formApi }) => {
      inFlight.current?.abort();
      const controller = new AbortController();
      inFlight.current = controller;
      try {
        const saved = await opts.save(value, { signal: controller.signal });
        // Reset baseline so isDirty returns to false; editing back to the saved
        // value leaves the form clean.
        formApi.reset(saved);
      } catch (err) {
        mapFormError(err, { form: formApi, messages });
        throw err; // re-throw so TanStack marks submit as failed
      } finally {
        if (inFlight.current === controller) inFlight.current = null;
      }
    },
    // The Save button is enabled on an invalid form on purpose; this is what pressing it buys.
    onSubmitInvalid: focusInvalid,
  });
}
```

---

## `lib/forms/useCreateForm.ts`

Same shape, no baseline reset; on success calls `onSuccess(result)`.

```ts
"use client";
import { useRef } from "react";
import { useForm } from "@tanstack/react-form";
import type { z } from "zod";
import type { AnyReactFormApi } from "./FormProvider";
import { useFocusFirstInvalid } from "./focusFirstInvalid";
import { mapFormError } from "./mapFormError";
import { useFormMessages } from "./messages";

export interface UseCreateFormOptions<TInput, TResult> {
  schema: z.ZodType<unknown, TInput>;
  defaultValues: TInput;
  submit: (value: TInput, ctx: { signal: AbortSignal }) => Promise<TResult>;
  onSuccess?: (result: TResult) => void;
}

export function useCreateForm<TInput, TResult>(
  opts: UseCreateFormOptions<TInput, TResult>,
): AnyReactFormApi {
  const inFlight = useRef<AbortController | null>(null);
  const messages = useFormMessages();
  const focusInvalid = useFocusFirstInvalid(messages);

  return useForm({
    defaultValues: opts.defaultValues,
    // `onChange` alone. With `onBlur` too, each keeps its own error: the one written on blur outlives
    // the correction until the next blur, so Enter does not submit, and pressing Save makes the
    // message vanish and the button move from under the pointer before the click lands.
    // `<FormField>` already waits for the blur before it shows anything.
    validators: { onChange: opts.schema },
    onSubmit: async ({ value, formApi }) => {
      inFlight.current?.abort();
      const controller = new AbortController();
      inFlight.current = controller;
      try {
        const result = await opts.submit(value, { signal: controller.signal });
        opts.onSuccess?.(result);
      } catch (err) {
        mapFormError(err, { form: formApi, messages });
        throw err;
      } finally {
        if (inFlight.current === controller) inFlight.current = null;
      }
    },
    // On an empty create form, pressing Create is how the user learns what is required.
    onSubmitInvalid: focusInvalid,
  });
}
```

---

## `lib/forms/FormField.tsx`

Thin render-prop over `<form.Field name>` + shadcn `Field`/`FieldLabel`/`FieldError`. The child receives a narrowed view of the TanStack field API.

```tsx
"use client";
import { type ReactNode } from "react";
import { useSelector } from "@tanstack/react-form";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field";
import { useFormContext } from "./FormProvider";

export interface FormFieldRenderProps {
  name: string;
  value: unknown;
  setValue: (value: unknown) => void;
  onBlur: () => void;
  touched: boolean;
  isValid: boolean;
  errors: string[];
  /** Spread onto the control as `aria-invalid`. Mirrors `:user-invalid`: the field was
   *  modified and left, or a submit was attempted. Never compute this in a component. */
  invalid: boolean;
  /** Spread onto the control as `aria-describedby`. The error element's id while the field
   *  is invalid, `undefined` otherwise — a permanent reference is read out before the user
   *  has touched the field, even when the text is hidden. */
  describedBy: string | undefined;
}

// Standard Schema validators (Zod) report issues as `{ message }`; function
// validators and `mapFormError` report plain strings.
function toMessage(error: unknown): string {
  if (typeof error === "string") return error;
  if (error && typeof error === "object" && "message" in error) {
    return String((error as { message: unknown }).message);
  }
  return "";
}

export function FormField({
  name,
  label,
  description,
  children,
}: {
  name: string;
  label: string;
  description?: string;
  children: (field: FormFieldRenderProps) => ReactNode;
}) {
  const form = useFormContext();
  // Reactive: `form.state` read directly does not re-render. One submit attempt flips every
  // field to invalid at once, which is what the failed-submit announcement needs.
  const submitAttempted = useSelector(form.store, (s) => s.submissionAttempts > 0);
  return (
    <form.Field name={name}>
      {(field) => {
        const { meta } = field.state;
        const errors = meta.errors.map(toMessage).filter(Boolean);
        // `:user-invalid`, not `:invalid`: modified and left, or a submit was attempted.
        // `meta.isTouched` alone is blur — it reports an error on a field tabbed straight through.
        const invalid =
          ((meta.isDirty && meta.isTouched) || submitAttempted) && !meta.isValid;
        const errorId = `${name}-error`;
        const shown = invalid && Boolean(errors[0]);
        return (
          <Field data-form-field={name} data-invalid={invalid}>
            <FieldLabel htmlFor={name}>{label}</FieldLabel>
            {children({
              name: field.name,
              value: field.state.value,
              setValue: field.handleChange,
              onBlur: field.handleBlur,
              touched: meta.isTouched,
              isValid: meta.isValid,
              errors,
              invalid,
              // Only while shown. `<FieldError>` is unmounted otherwise, so a stale id
              // would point at nothing — and a permanent one is announced too early.
              describedBy: shown ? errorId : undefined,
            })}
            {description && <FieldDescription>{description}</FieldDescription>}
            {/* `errors`, not children: a UI SDK `FieldError` shows children only when the browser's
                own validity fails, and the message stays invisible. `errors` shows in both kits. */}
            {shown && <FieldError id={errorId} errors={[{ message: errors[0] }]} />}
          </Field>
        );
      }}
    </form.Field>
  );
}
```

---

## `lib/forms/FormActions.tsx`

Save + Reset button row. Reads form state via `form.Subscribe` so only this subtree re-renders on state changes.

```tsx
"use client";
import { Button } from "@/components/ui/button";
import { useFormContext } from "./FormProvider";
import { useFormMessages } from "./messages";

export function FormActions({
  submitLabel,
  submittingLabel,
  resetLabel,
  requireDirty = true,
}: {
  submitLabel: string;
  submittingLabel: string;
  resetLabel?: string;
  requireDirty?: boolean;
}) {
  const form = useFormContext();
  const messages = useFormMessages();
  return (
    <form.Subscribe
      // Deliberately NOT `s.canSubmit` — TanStack's own `canSubmit` folds in validity, which is
      // the gate we removed. See the `forms` skill, §The Save button is not a validity light.
      selector={(s) => ({
        isSubmitting: s.isSubmitting,
        isDirty: s.isDirty,
      })}
    >
      {({ isSubmitting, isDirty }) => (
        <div className="flex justify-end gap-2">
          <Button
            type="button"
            variant="ghost"
            disabled={!isDirty || isSubmitting}
            onClick={() => form.reset()}
          >
            {resetLabel ?? messages.reset}
          </Button>
          <Button
            type="submit"
            // Disabled when there is nothing to save, or a save is in flight. An invalid form
            // keeps an enabled button: pressing it is how the user is told what is wrong.
            disabled={isSubmitting || (requireDirty && !isDirty)}
          >
            {isSubmitting ? submittingLabel : submitLabel}
          </Button>
        </div>
      )}
    </form.Subscribe>
  );
}
```

---

## `lib/forms/mapFormError.ts`

Discriminated-union routing for thrown errors. Extend `switch` cases as the project's error classes evolve. **Single source of truth** for form-level error UI.

The two `// forms:toast-*` lines are the only toast-specific code. The template ships the Base UI
variant; `scaffold_lib_forms.py` swaps them for `import { toast } from "sonner"` /
`toast.error(message)` when the project has `components/ui/sonner.tsx` instead.

```ts
"use client";
import type { AnyFormApi } from "@tanstack/react-form";
import type { FormMessages } from "./messages";
import { toast } from "@/components/ui/toast"; // forms:toast-import

export interface FormErrorContext {
  // form-core's FormApi is enough here (setFieldMeta); the hooks pass `formApi`.
  form: AnyFormApi;
  messages: FormMessages;
}

function notifyError(message: string): void {
  toast.add({ title: message, type: "error" }); // forms:toast-call
}

// Project-specific error classes (edit to match your services layer)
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
    // Redirect to your auth-refresh route — project-specific.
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
    let unseen: string | undefined;
    for (const [field, [message]] of Object.entries(err.errors)) {
      if (!message) continue;
      if (!form.fieldInfo[field]?.instance) {
        // Not on the page: an error set here would block every later submit with nothing to see.
        unseen ??= message;
        continue;
      }
      // The `onSubmit` slot, which TanStack clears as soon as the user types a valid value.
      // It never clears a field's `onServer`: the form would stay blocked after the correction.
      form.setFieldMeta(field, (meta) => ({
        ...meta,
        errorMap: { ...meta.errorMap, onSubmit: message },
      }));
    }
    notifyError(unseen ?? messages.fields);
    return;
  }
  if (err instanceof ServerProblem) {
    notifyError(err.detail);
    return;
  }
  if (err instanceof TypeError) {
    // Network failure
    notifyError(messages.network);
    return;
  }
  notifyError(messages.generic);
}
```

---

## Notes

- **Adapt error classes** to your services layer. The `mapFormError` switch is the single source of truth — every form behaves identically because every form routes through it.
- **The form state stays dirty on error** so the user can fix and retry without losing edits.
- **`requireDirty` defaults to true** on `<FormActions>` for edit forms; pass `requireDirty={false}` for create forms (or split the component if your team prefers).
- **AbortController** is wired inside the hooks so re-submitting cancels the in-flight request. The button being disabled during submit is the primary defense; AbortController is the backstop for out-of-order resolution after reset.
- **i18n**: the toolkit's own sentences are in `lib/forms/messages.ts` (`toolkit-shared.md`). `FormActions` takes its labels as props: `resetLabel` can be left out, its default is there too.
