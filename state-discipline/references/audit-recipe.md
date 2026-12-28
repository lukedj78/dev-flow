# Audit recipe — `state-discipline`

Run when the user asks: "audit against state-discipline", "find every useEffect", "scan for prop mirrors", "/audit-state".

**Do not modify code during the audit.** Produce a report only.

---

## Step 1 — confirm scope

```bash
jq -r '.stack.framework, .stack.nextjs_version' .workflow/meta.json
jq -r '.dependencies.next' package.json
```

Refuse if not Next 16 / App Router.

### Lint baseline

Check if the rule banning bare `useEffect` is already in place, ours or an older `no-restricted-syntax`:

```bash
rg -n "no-bare-effect|callee\.name='useEffect'" -g 'eslint.config.*' -g '.eslintrc*' --hidden
```

If not, that's a top-of-report finding — the lint rule prevents regression. Add it as part of the fix plan
(`assets/eslint-no-bare-effect.mjs`, SKILL.md § The Rule). If it is, also read the lines that disable it:

```bash
rg -n "eslint-disable.*no-bare-effect" -g '!node_modules' -g '!.next'
```

---

## Step 2 — scan for violations

### A. Bare `useEffect` (not `useMountEffect`) — HIGH

```bash
# All useEffect call sites
rg -n --type=ts -e '\buseEffect\(' \
  -g '!node_modules' -g '!.next' -g '!**/use-mount-effect.*' .
```

Every hit needs a rung-1-to-7 justification. The legitimate landing points are `useMountEffect` (rung 7) and a subscription that follows a changing value, disabled with its reason.

### B. `useState` mirroring a prop (with sync `useEffect`) — HIGH

```bash
# useState(x) whose setter is called with the same x inside an effect
rg -nUP --type=ts 'const \[\w+, (set\w+)\] = useState(?:<[^(]*>)?\(\s*(\w+)\s*\)[\s\S]{0,800}?useEffect\([\s\S]{0,300}?\1\(\s*\2\s*\)' \
  -g '!node_modules' -g '!.next' .
```

The pattern: `const [x, setX] = useState(propX); useEffect(() => setX(propX), [propX])`. Wrong — derive or `key`.

### C. Derived value computed via `useEffect + setState` — MEDIUM

```bash
# an effect whose body sets state and touches no network or subscription: read each hit
rg -nUP --type=ts 'useEffect\(\s*\(\)\s*=>\s*(?:(?!fetch|await|then\(|subscribe|addEventListener|\}, \[)[\s\S]){0,400}?\bset[A-Z]\w*\(' \
  -g '!node_modules' -g '!.next' .
```

If the effect's body is pure computation → derive during render (or `useMemo` if expensive).

### D. URL-shaped state in `useState` — HIGH

```bash
# useState whose name suggests URL-shape concerns
rg -nPi --type=ts '\[\s*\w*(tab|filter|page|range|sort|search|query|status|category)\w*\s*,\s*set\w+\]\s*=\s*(React\.)?useState' \
  -g '!node_modules' -g '!.next' .
```

Open each candidate. If the state drives a fetch or affects what's rendered "globally" → URL.

### E. `useEffect` calling `setState` to react to its own state — MEDIUM

```bash
# an effect that sets a state variable it also depends on
rg -nUP --type=ts 'const \[(\w+), (set\w+)\] = (?:React\.)?useState[\s\S]{0,1500}?useEffect\((?:(?!useEffect\()[\s\S]){0,600}?\b\2\((?:(?!useEffect\()[\s\S]){0,600}?\}, \[[^\]]*\b\1\b' \
  -g '!node_modules' -g '!.next' .
```

Inspect by eye — these are subtle. If the effect reads a state var and sets it (or a derived one) → derive during render instead.

### F. Side effect (toast/navigate) inside `useEffect` triggered by a flag — MEDIUM

```bash
rg -nUP --type=ts 'useEffect\((?:(?!\}, \[)[\s\S]){0,600}?(toast[.(]|router\.(push|replace)\()' \
  -g '!node_modules' -g '!.next' .
```

Toasts and navigations belong in event handlers (rung 5), not effects triggered by state flags.

### G. Hand-rolled optimistic UI (no `useOptimistic`) — LOW

```bash
rg -nP --type=ts 'set[A-Z]\w*\(.*(pending|sending|optimistic):\s*true' \
  -g '!node_modules' -g '!.next' .
```

If the file doesn't import `useOptimistic` from React → refactor to use it.

### H. Reset-on-identity via `useEffect` instead of `key` — MEDIUM

```bash
# an effect that depends on an id and sets a state back to an empty value
rg -nUP --type=ts 'useEffect\((?:(?!\}, \[)[\s\S]){0,400}?\bset[A-Z]\w*\(\s*(""|null|0|false|\[\]|\{\}|undefined)\s*\)(?:(?!\}, \[)[\s\S]){0,400}?\}, \[[^\]]*[iI]d\b' \
  -g '!node_modules' -g '!.next' .
```

The pattern: `useEffect(() => setX(""), [userId])`. Wrong — `<Comp key={userId} />` instead.

---

## Step 3 — produce the report

Markdown grouped by violation kind (A–H). For each finding:

- File path + line.
- 3–5 line excerpt.
- Which rung from the SKILL.md ladder it should land on.
- Corrected approach in one sentence.
- Severity per the table above.

Summary table:

```
| Violation | High | Medium | Low | Total |
|---|---|---|---|---|
| A — Bare useEffect            | n | – | – | n |
| B — useState mirroring a prop | n | – | – | n |
| C — Derived via useEffect+setState | – | n | – | n |
| D — URL-shaped state in useState | n | – | – | n |
| E — useEffect setState chain     | – | n | – | n |
| F — Side effect in useEffect from flag | – | n | – | n |
| G — Hand-rolled optimistic UI    | – | – | n | n |
| H — Reset-via-useEffect not key  | – | n | – | n |
| Total | N | N | N | N |
```

---

## Step 4 — recommended fix order

1. **Add the lint rule** (Step 1 finding) — `assets/eslint-no-bare-effect.mjs`, at `warn` while you fix. Prevents regression while you fix.
2. **B + H** — straightforward refactors (derive / key). High-impact, mechanical.
3. **A** — surveys all `useEffect` sites; each gets either deleted (rungs 1–6) renamed to `useMountEffect` (rung 7), or kept as a subscription with its reason. Then the rule goes to `error`.
4. **D** — URL migration. UX change; one filter set per commit; screenshot diff.
5. **C + E** — derivation refactors. Reduce re-render churn.
6. **F** — move side effects to event handlers. Often co-located with bug fixes.
7. **G** — `useOptimistic` adoption. Low priority unless the optimistic UI has known race-condition bugs.

---

## Step 5 — offer next steps

1. **Enable the lint rule** — single PR.
2. **Fix one violation kind across the codebase** — pick B first (highest signal).
3. **Fix one component at a time** — top-down through the report.
4. **Open a tracking issue** — GitHub issue with checklist; suggest a "useEffect-ectomy" milestone.

Wait for user to choose.
