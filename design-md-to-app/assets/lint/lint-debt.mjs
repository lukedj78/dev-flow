#!/usr/bin/env node
// Written by design-md-to-app/scripts/setup_design_lint.py — re-run it to update.
// The project's lint debt: every warning still in this package, by rule and by folder. It only goes down — a file a
// branch touches is left clean (lint-changed.mjs) — and every pull request reports the number until it is zero.
//
//   node scripts/lint-debt.mjs oxlint|eslint            # the table
//   node scripts/lint-debt.mjs oxlint|eslint --json     # the same as JSON
import { execFileSync } from "node:child_process"
import path from "node:path"

const tool = process.argv[2] === "eslint" ? "eslint" : "oxlint"
function run(cmd, args) {
  try {
    return execFileSync(cmd, args, { encoding: "utf8", maxBuffer: 1 << 28, stdio: ["ignore", "pipe", "pipe"] })
  } catch (e) {
    return e.stdout
  }
}
const all = tool === "oxlint"
  ? (JSON.parse(run("npx", ["--no-install", "oxlint", "--format", "json"])).diagnostics ?? [])
      .map((d) => ({ file: d.filename, rule: d.code, warning: d.severity === "warning" }))
  : JSON.parse(run("npx", ["--no-install", "eslint", ".", "-f", "json"])).flatMap((r) => r.messages.map((m) => ({
      file: path.relative(process.cwd(), r.filePath), rule: m.ruleId ?? "parse", warning: m.severity === 1 })))
const warnings = all.filter((d) => d.warning)
const errors = all.length - warnings.length
const byRule = new Map()
for (const d of warnings) {
  const folder = d.file.split(/[\\/]/)[0]
  const row = byRule.get(d.rule) ?? { total: 0, folders: new Map() }
  row.total++
  row.folders.set(folder, (row.folders.get(folder) ?? 0) + 1)
  byRule.set(d.rule, row)
}
const rows = [...byRule].sort((a, b) => b[1].total - a[1].total)
const files = new Set(warnings.map((d) => d.file)).size
if (process.argv.includes("--json")) {
  console.log(JSON.stringify({ warnings: warnings.length, errors, files,
    rules: Object.fromEntries(rows.map(([rule, r]) => [rule, { total: r.total, folders: Object.fromEntries(r.folders) }])) }, null, 1))
} else {
  for (const [rule, r] of rows) {
    const folders = [...r.folders].sort((a, b) => b[1] - a[1]).map(([f, n]) => `${f} ${n}`).join(", ")
    console.log(`${String(r.total).padStart(5)}  ${rule}  (${folders})`)
  }
  console.log(`\n${warnings.length} warning(s) in ${files} file(s), ${errors} error(s).`)
}
