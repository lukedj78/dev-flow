#!/usr/bin/env node
// Written by design-md-to-app/scripts/setup_design_lint.py — re-run it to update.
// A file touched is a file left clean: Oxlint with no warning allowed on every file this branch changes against
// main (committed, staged, unstaged or new). The rest of the project's warnings are debt, counted by lint-debt.mjs, and
// go down as files are touched; no cap makes them look normal. `npm run lint` runs this after an errors-only pass
// over the whole tree.
//
//   node scripts/lint-changed.mjs                 # against the merge base with origin/main (or main)
//   LINT_BASE=<ref> node scripts/lint-changed.mjs # against another ref
import { execFileSync } from "node:child_process"
import { existsSync } from "node:fs"

const git = (...args) => execFileSync("git", args, { encoding: "utf8" }).trim()
const tryGit = (...args) => {
  try {
    return git(...args)
  } catch {
    return ""
  }
}

function base() {
  if (process.env.LINT_BASE) return process.env.LINT_BASE
  for (const ref of ["origin/main", "main"]) {
    const mb = tryGit("merge-base", "HEAD", ref)
    if (mb) return mb
  }
  return "HEAD"
}

const from = base()
const lines = (s) => s.split("\n").filter(Boolean)
const files = [...new Set([
  ...lines(tryGit("diff", "--name-only", "--diff-filter=ACMR", from)),
  ...lines(tryGit("ls-files", "--others", "--exclude-standard")),
])].filter((f) => /\.(m?[jt]sx?)$/.test(f) && !f.startsWith("public/") && existsSync(f))

if (files.length === 0) {
  console.log("lint:changed — no source file changed against", from.slice(0, 12))
  process.exit(0)
}
try {
  execFileSync("npx", ["oxlint", "--deny-warnings", ...files], { stdio: "inherit" })
  console.log(`lint:changed — ${files.length} changed file(s), no warning`)
} catch {
  console.error(`\nlint:changed — a file this branch touches must be left with no warning (${files.length} checked).`)
  console.error("Fix what it reports in those files; a missing variant goes into the component, never a disable.")
  process.exit(1)
}
