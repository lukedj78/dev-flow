#!/usr/bin/env node
// Written by design-md-to-app/scripts/setup_design_lint.py — re-run it to update.
// The project's lint debt: every Oxlint warning still in the tree, by rule and by folder. It only goes down — a file a
// branch touches is left clean (lint-changed.mjs) — and every pull request reports the number until it is zero.
//
//   npm run lint:debt            # the table
//   npm run lint:debt -- --json  # the same as JSON
import { execFileSync } from "node:child_process"

let out
try {
  out = execFileSync("npx", ["oxlint", "--format", "json"], { encoding: "utf8", maxBuffer: 1 << 28 })
} catch (e) {
  out = e.stdout
}
const diagnostics = JSON.parse(out).diagnostics ?? []
const warnings = diagnostics.filter((d) => d.severity === "warning")
const errors = diagnostics.length - warnings.length
const byRule = new Map()
for (const d of warnings) {
  const folder = d.filename.split("/")[0]
  const row = byRule.get(d.code) ?? { total: 0, folders: new Map() }
  row.total++
  row.folders.set(folder, (row.folders.get(folder) ?? 0) + 1)
  byRule.set(d.code, row)
}
const rows = [...byRule].sort((a, b) => b[1].total - a[1].total)
if (process.argv.includes("--json")) {
  console.log(JSON.stringify({ warnings: warnings.length, errors, files: new Set(warnings.map((d) => d.filename)).size,
    rules: Object.fromEntries(rows.map(([rule, r]) => [rule, { total: r.total, folders: Object.fromEntries(r.folders) }])) }, null, 1))
} else {
  for (const [rule, r] of rows) {
    const folders = [...r.folders].sort((a, b) => b[1] - a[1]).map(([f, n]) => `${f} ${n}`).join(", ")
    console.log(`${String(r.total).padStart(5)}  ${rule}  (${folders})`)
  }
  console.log(`\n${warnings.length} warning(s) in ${new Set(warnings.map((d) => d.filename)).size} file(s), ${errors} error(s).`)
}
