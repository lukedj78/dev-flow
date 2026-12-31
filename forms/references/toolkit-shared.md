# Toolkit reference — the files both backends share

`lib/forms/messages.ts` and `lib/forms/focusFirstInvalid.ts` are the same under TanStack Form and
react-hook-form. `scaffold_lib_forms.py` writes them next to the backend's own files
(`toolkit-tanstack.md`, `toolkit-rhf.md`).

---

## `lib/forms/messages.ts`

Every sentence the toolkit itself says. The hooks read it with `useFormMessages()` and hand it to
`mapFormError` and `focusFirstInvalid`, which are plain functions and cannot call a hook.

The script picks the version from `meta.json`:

| `stack.i18n` | What is written |
|---|---|
| `"next-intl"`, or next-intl in `package.json` | the [next-intl version](#messagests-with-next-intl); the script prints the keys to add to each `messages/<locale>.json` |
| anything else | this one, in Italian when `stack.locales[0]` is `it`, otherwise in English. Another i18n library: replace the body of `useFormMessages()` with its own hook |

```ts
"use client";

export interface FormMessages {
  forbidden: string;
  /** The server rejected some fields; each one shows its own message. */
  fields: string;
  network: string;
  generic: string;
  /** The default label of the button that takes the edits back. */
  reset: string;
  /** Read out by a screen reader after a failed submit, only when `count` is more than one. */
  invalidCount: (count: number) => string;
}

const messages: FormMessages = {
  forbidden: "You don't have permission to do this.",
  fields: "Some fields need attention.",
  network: "Network error. Please retry.",
  generic: "Something went wrong.",
  reset: "Reset",
  invalidCount: (count) => `${count} fields need attention`,
};

export function useFormMessages(): FormMessages {
  return messages;
}
```

## messages.ts with next-intl

```ts
"use client";
import { useTranslations } from "next-intl";

export interface FormMessages {
  forbidden: string;
  /** The server rejected some fields; each one shows its own message. */
  fields: string;
  network: string;
  generic: string;
  /** The default label of the button that takes the edits back. */
  reset: string;
  /** Read out by a screen reader after a failed submit, only when `count` is more than one. */
  invalidCount: (count: number) => string;
}

export function useFormMessages(): FormMessages {
  const t = useTranslations("forms.toolkit");
  return {
    forbidden: t("forbidden"),
    fields: t("fields"),
    network: t("network"),
    generic: t("generic"),
    reset: t("reset"),
    invalidCount: (count) => t("invalidCount", { count }),
  };
}
```

---

## `lib/forms/focusFirstInvalid.ts`

The other half of the submit gate. Our Save button does not block on validity, so a failed submit
actually happens — and a failed submit is the moment the platform reserves for telling the user what
is wrong.

```ts
"use client";
import { useEffect, useEffectEvent, useState } from "react";
import { announce } from "@/lib/a11y/announcer";
import type { FormMessages } from "./messages";

/**
 * Returns the function to call when a submit fails validation. The focus moves after the next commit:
 * both libraries report the failure before React has put `aria-invalid` on the controls.
 */
export function useFocusFirstInvalid(messages: FormMessages): () => void {
  const [failures, setFailures] = useState(0);
  const focus = useEffectEvent(() => focusFirstInvalid(messages));
  useEffect(() => {
    if (failures > 0) focus();
  }, [failures]);
  return () => setFailures((n) => n + 1);
}

export function focusFirstInvalid(messages: FormMessages): void {
  // The submit came from a control inside the form — the Save button, or the field the user
  // pressed Enter in — so the active element locates the right form without any plumbing.
  // A programmatic submit with focus elsewhere does nothing.
  const formEl = (document.activeElement as HTMLElement | null)?.closest("form") ?? null;
  const invalid = formEl?.querySelectorAll<HTMLElement>('[aria-invalid="true"]') ?? [];

  // Focus announces that field's own message through `aria-describedby`.
  invalid[0]?.focus();

  // Fields, not controls: a question with six radio buttons marks all six. `<FormField>` marks its
  // field; outside it, the group is the question.
  const fields = new Set(
    Array.from(
      invalid,
      (control) =>
        control.closest("[data-form-field]") ??
        control.closest('[role="radiogroup"], [role="group"], fieldset') ??
        control,
    ),
  );

  // The count is the thing focus cannot say, so it is the only thing the region says.
  // One field: focus already read it out, and repeating it talks over the screen reader.
  if (fields.size > 1) announce(messages.invalidCount(fields.size));
}
```

⚠️ **On a long form, focusing the first invalid field is the wrong affordance** — the user is thrown
to the top with no sense of how much is wrong. Past roughly eight fields, render an error summary
(a heading, then a link per invalid field), focus the heading, and have the links move focus to the
controls. Same function, different target.
