# Theme system and the page's live region

Steps 4.6 and 4.6b of `SKILL.md`. Read it when wiring the root layout.

## Step 4.6 — Theme system + dark/light toggle

`registry.json` already produces both `cssVars.light` and `cssVars.dark` blocks. Without a runtime toggle, the dark variant is dead code. **Wire the toggle as part of the scaffold** — every project gets dark mode for free, plus a keyboard shortcut.

#### Install + components

```bash
pnpm add next-themes
```

Generate two components in `components/theme/`:

**`components/theme/theme-provider.tsx`** — a thin client wrapper around `next-themes`:

```tsx
"use client";
import * as React from "react";
import { ThemeProvider as NextThemesProvider } from "next-themes";

export function ThemeProvider({
  children,
  ...props
}: React.ComponentProps<typeof NextThemesProvider>) {
  return <NextThemesProvider {...props}>{children}</NextThemesProvider>;
}
```

**`components/theme/mode-toggle.tsx`** — a client button with global keyboard shortcut on `D`:

The component must:
- Render a `<Button variant="ghost" size="icon">` showing `<Sun>` when the resolved theme is `dark` and `<Moon>` when light.
- Use `useTheme()` from `next-themes`.
- Use a `mounted` state guard to avoid SSR/CSR mismatch (return an inert placeholder until mounted).
- Register a `keydown` listener on `window` that toggles theme when `D` is pressed AND:
  - No modifier keys (Cmd / Ctrl / Alt) are held.
  - The user is NOT typing — exclude `INPUT`, `TEXTAREA`, `SELECT`, `contentEditable`. **This rule is critical** — without it, every time the user types a `D` in a form, the theme flips.
- Show a tooltip / `aria-label` mentioning the shortcut: `aria-label={\`Toggle theme (current: ${resolvedTheme}). Shortcut: D\`}`.

A reference implementation lives at `references/mode-toggle.template.tsx` — copy-and-rename instead of writing from scratch.

#### Wiring

In `app/layout.tsx`:

```tsx
import { ThemeProvider } from "@/components/theme/theme-provider";

<html lang="..." suppressHydrationWarning>
  <body>
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem disableTransitionOnChange>
      {children}
    </ThemeProvider>
  </body>
</html>
```

`suppressHydrationWarning` on `<html>` is required by `next-themes` to avoid React warnings on the first paint when the theme class is applied.

Mount `<ModeToggle />` in **both** the public site shell (`SiteTopNav` next to the primary CTA) and the internal app shell (`AppShell` topbar next to notifications/help). Users hit it from either context.

#### Default mode

Use `defaultTheme="light"` unless the source DESIGN.md explicitly declares dark as canonical (some editorial brands do — Aetherfield is light-only, Notarius is light-only, devops-graphite is dark-by-default). `enableSystem` lets the user's OS preference win on first visit.

## Step 4.6b — The page's live region (one per app)

🔴 **One polite live region, mounted once in the root layout.** Everything that happens without the
user's focus moving — a form rejecting a field on blur, a filter returning nothing, a row removed —
has no way to reach a screen reader otherwise, and each feature inventing its own region is how an
app ends up with five that each announce unreliably.

`lib/a11y/announcer.tsx`:

```tsx
"use client";
import { useEffect, useState } from "react";

// Module-level, so non-React code (a form hook, a service) can announce without a context.
let setMessage: ((text: string) => void) | null = null;

/** Say something to assistive technology. Safe to call from anywhere, no-op before mount. */
export function announce(text: string): void {
  setMessage?.(text);
}

export function Announcer() {
  const [message, set] = useState("");
  useEffect(() => {
    setMessage = (text) => {
      // Re-announce an identical message: a region is read when its text CHANGES, so setting
      // the same string twice says nothing. The zero-width space makes it a change.
      set((prev) => (prev === text ? `${text}\u200b` : text));
    };
    return () => {
      setMessage = null;
    };
  }, []);
  return (
    <div
      role="status"
      aria-live="polite"
      aria-atomic="true"
      className="sr-only"
    >
      {message}
    </div>
  );
}
```

Mount it next to the `<Toaster>` in `app/layout.tsx`, inside `<ThemeProvider>`:

```tsx
<ThemeProvider …>
  {children}
  <Announcer />
  <Toaster />
</ThemeProvider>
```

- ⚠️ **A `components/ui/toast.tsx` without `"use client"`** (ui-agent's, until its registry adds the line)
  cannot be rendered by the layout, which is a server component: the build stops with *"Functions cannot be
  passed directly to Client Components"* (Next 16.5.3, 2026-12-31). Render it from a client file, and that
  one from the layout:

  ```tsx
  // app/toast-host.tsx
  "use client";
  import { Toaster } from "@/components/ui/toast";

  export function ToastHost() {
    return <Toaster />;
  }
  ```

  `check_ui_registry.py` finds every component of the kit in this condition (U7, P9).
- ⚠️ **The region must be in the DOM from first paint, empty.** A region inserted at the same moment
  as its text is not announced reliably — that is the whole failure mode it exists to avoid.
- **`sr-only`, not `hidden`.** `display: none` removes it from the accessibility tree and nothing is
  read. Tailwind's `sr-only` keeps it rendered and off-screen.
- **It is not the toaster.** The toast reports the outcome of an action the user took deliberately;
  the region reports something that changed without their focus moving. `forms` relies on this split
  — see its §The Save button is not a validity light.
- `aria-live="assertive"` interrupts whatever is being read. Reserve it for something the user must
  hear now, such as a session about to expire; everything else is polite.
