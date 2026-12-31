#!/usr/bin/env node
// Written by design-md-to-app/scripts/setup_design_lint.py — re-run it to update.
// A file touched is a file left clean. One lint run over this package, then three checks:
//   - an error anywhere fails;
//   - a finding of a --zero rule anywhere fails (the hand-made UI rule: on ESLint with eslint-plugin-only-warn every
//     rule reports as a warning, so this is what keeps it at zero across the tree);
//   - any warning in a file this branch changes against the branch it was cut from (committed, staged, unstaged or new) fails.
// The rest of the warnings are debt, counted by lint-debt.mjs, that only goes down; no cap makes them look normal.
//
//   node scripts/lint-changed.mjs oxlint|eslint [--zero rule,rule]
//   LINT_BASE=<ref> node scripts/lint-changed.mjs …   # against a ref of your own
// It was cut from `main`, or from the integration branch that git-flow's config names: the nearest of the two.
import { execFileSync } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import path from "node:path"

const args = process.argv.slice(2)
const tool = args[0] === "eslint" ? "eslint" : "oxlint"
const zi = args.indexOf("--zero")
const zero = new Set(zi >= 0 ? (args[zi + 1] ?? "").split(",").filter(Boolean) : [])

const tryGit = (...a) => {
  try {
    return execFileSync("git", a, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim()
  } catch {
    return ""
  }
}
const lines = (s) => s.split("\n").filter(Boolean)

const stop = (why) => {
  console.error(`lint:changed — ${why}`)
  process.exit(1)
}

function base() {
  if (process.env.LINT_BASE) return process.env.LINT_BASE
  if (tryGit("rev-parse", "--is-inside-work-tree") !== "true") console.error("lint:changed — no git repository here: only errors are looked at, no warning")
  if (!tryGit("rev-parse", "--verify", "--quiet", "HEAD")) return "" // no commit yet: nothing to compare with
  let develop
  try {
    develop = JSON.parse(readFileSync(path.join(tryGit("rev-parse", "--show-toplevel"), ".github/git-flow/config.json"), "utf8")).develop
  } catch {
    // no git-flow here
  }
  const near = [develop, "main", "master"].filter(Boolean)
    .map((b) => tryGit("merge-base", "HEAD", `origin/${b}`) || tryGit("merge-base", "HEAD", b)).filter(Boolean)
    .map((mb) => [Number(tryGit("rev-list", "--count", `${mb}..HEAD`)), mb]).sort((a, b) => a[0] - b[0])
  if (near.length) return near[0][1]
  // a pass that looked at no file would be read as a yes
  if (!process.env.GITHUB_ACTIONS)
    return stop(`no branch to compare with (${[develop, "main", "master"].filter(Boolean).join(", ")}, here or on origin): fetch it, or say it with LINT_BASE=<ref>`)
  // GitHub checks out a pull request as one merge commit and no branch: its first parent is where the change goes
  const parent = tryGit("rev-parse", "--verify", "--quiet", "HEAD^1")
  return parent || stop("this checkout has one commit, so nobody can tell what changed: give actions/checkout `fetch-depth: 2`")
}

// paths from git are relative to the repository; this package may be a folder of it (a monorepo app)
const prefix = tryGit("rev-parse", "--show-prefix")
const from = base()
if (from && !tryGit("rev-parse", "--verify", "--quiet", `${from}^{commit}`)) stop(`${from} is not a commit of this repository, so nobody can tell what changed`)
const changed = new Set(
  [...lines(from ? tryGit("diff", "--name-only", "--diff-filter=ACMR", from, "--", ".") : tryGit("ls-files", "--full-name", "--", ".")),
   ...lines(tryGit("ls-files", "--others", "--exclude-standard", "--full-name", "--", "."))]
    .filter((f) => f.startsWith(prefix))
    .map((f) => f.slice(prefix.length))
    .filter((f) => /\.(m?[jt]sx?)$/.test(f) && existsSync(f)),
)

function run(cmd, cmdArgs) {
  try {
    return execFileSync(cmd, cmdArgs, { encoding: "utf8", maxBuffer: 1 << 28, stdio: ["ignore", "pipe", "pipe"] })
  } catch (e) {
    return e.stdout // a finding at "error" exits non-zero; the report is still on stdout
  }
}

/** Every finding as { file, line, rule, error, message }, file relative to this package. */
function findings() {
  if (tool === "oxlint") {
    const out = run("npx", ["--no-install", "oxlint", "--format", "json"])
    return (JSON.parse(out).diagnostics ?? []).map((d) => {
      const m = /^([\w@/.-]+)\((.+)\)$/.exec(d.code ?? "")
      return { file: d.filename, line: d.labels?.[0]?.span?.line ?? 0, rule: m ? `${m[1]}/${m[2]}` : d.code,
               error: d.severity === "error", message: d.message }
    })
  }
  const out = run("npx", ["--no-install", "eslint", ".", "-f", "json"])
  return JSON.parse(out).flatMap((r) => r.messages.map((m) => ({
    file: path.relative(process.cwd(), r.filePath).split(path.sep).join("/"), line: m.line ?? 0,
    rule: m.ruleId ?? "parse", error: m.severity === 2 || m.fatal, message: m.message,
  })))
}

const all = findings()
const failing = all.filter((f) => f.error || zero.has(f.rule) || changed.has(f.file))
for (const f of failing.slice(0, 200)) console.error(`${f.file}:${f.line}  ${f.rule}  ${f.message.split("\n")[0]}`)
if (failing.length > 200) console.error(`… and ${failing.length - 200} more`)
if (failing.length) {
  console.error(`\nlint:changed — ${failing.length} finding(s): errors anywhere, ${[...zero].join(", ") || "no zero rule"} ` +
    `anywhere, and any warning in the ${changed.size} file(s) this branch changes. A file you touch, you leave clean;`)
  console.error("a missing variant goes into the component, never a disable.")
  process.exit(1)
}
console.log(`lint:changed — ${changed.size} changed file(s), no warning; no error in the tree ` +
  `(${all.length} warning(s) of debt elsewhere: npm run lint:debt)`)
