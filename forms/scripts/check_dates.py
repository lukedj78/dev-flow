#!/usr/bin/env python3
"""check_dates.py — find the dates and times that read wrong for someone in another zone or locale.

    python3 forms/scripts/check_dates.py <src-dir> [--json]

Every finding below looks fine in a screenshot taken on the author's machine, and is wrong for someone
else: a due date saved as "2026-12-24" shows Dec 23 in New York, "today" from `toISOString()` is
tomorrow after 9 pm there, 03/04 is March to one reader and April to the next. The rules come from the
date-craft skill (Batuhan Karasakal, https://www.itsbatu.com/skills/date-craft/, read 2026-12-20); this
is an independent implementation in Python, no code was copied.

Each finding is `✗` (almost certainly a bug) or `?` (look at it in context: a duration in milliseconds is
fine, a calendar day in milliseconds is not). Read every finding before changing anything. A line that is
right on purpose carries `date-check: ok <reason>` on it or on the line above, and is then skipped.

Exit codes: 0 = no `✗` (there may be `?`), 1 = at least one `✗`, 2 = bad arguments.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte"}
SKIP_DIRS = {"node_modules", ".next", ".turbo", "dist", "build", "out", "coverage", ".git", ".vercel",
             "storybook-static", ".expo"}
OK_MARK = re.compile(r"date-check:\s*ok\b")
# Plain-date arithmetic done explicitly in UTC (noon, or Date.UTC) is the safe pattern: the day can't
# slip and daylight saving doesn't exist there. These rules stay quiet on such a line.
EXPLICIT_UTC = re.compile(r"""Date\.UTC\(|T\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?Z\b|\.setUTCDate\(""")
QUIET_ON_UTC = {"D1b", "D2b", "D7"}


@dataclass(frozen=True)
class Rule:
    code: str
    severity: str  # "✗" or "?"
    pattern: re.Pattern
    message: str


# A numeric month next to a day, in the token languages people actually use:
# date-fns / Luxon (MM, M, dd, d), dayjs / moment (MM, DD), strftime (%m, %d). ISO's yyyy-MM-dd is
# unambiguous (the year comes first), so a month/day pair right after a year is not a finding.
_NUM_MONTH_DAY = (
    r"""["'`][^"'`\n]*?(?:"""
    r"""(?<![yYuU][/.\-])\bM{1,2}[/.\-][dD]{1,2}\b|\b[dD]{1,2}[/.\-]M{1,2}\b|"""  # date-fns, Luxon, dayjs, moment
    r"""(?<!%Y-)%m[/.\-]%d|%d[/.\-]%m"""                            # strftime
    r""")[^"'`\n]*["'`]"""
)

RULES: list[Rule] = [
    Rule("D1", "✗",
         re.compile(r"""\bnew\s+Date\(\s*["'`]\d{4}-\d{2}-\d{2}["'`]\s*\)"""),
         "a date-only string is parsed as midnight UTC: shown in the user's zone, Dec 24 becomes Dec 23 west "
         "of Greenwich. Keep a plain date as the string, or build it from its parts in the user's zone"),
    Rule("D1b", "?",
         re.compile(r"""\bDate\.parse\(\s*["'`]\d{4}-\d{2}-\d{2}["'`]\s*\)"""),
         "a date-only string becomes midnight UTC: fine when everything it is compared with is UTC too, "
         "wrong as soon as it meets a local time or is shown in the user's zone"),
    Rule("D2", "✗",
         re.compile(r"""(?:new\s+Date\(\s*\)|Date\.now\(\)|\b(?:today|now|clock)\b)[^;\n]*?\.toISOString\(\)\s*"""
                    r"""(?:\.\s*(?:slice|substring|substr)\(\s*0\s*,\s*10\s*\)|\.\s*split\(\s*["']T["']\s*\))"""),
         "'today' is taken in UTC, so after evening in the Americas (or before morning in Asia) it is the "
         "wrong day. Count the day in the user's zone (Intl.DateTimeFormat with timeZone, formatToParts)"),
    Rule("D2b", "?",
         re.compile(r"""toISOString\(\)\s*\.\s*(?:slice|substring|substr)\(\s*0\s*,\s*10\s*\)"""
                    r"""|toISOString\(\)\s*\.\s*split\(\s*["']T["']\s*\)"""),
         "the day of a Date read in UTC: right if the Date was built in UTC (Date.UTC, 'T12:00:00Z'), "
         "wrong if it holds a local instant"),
    Rule("D3", "✗",
         re.compile(_NUM_MONTH_DAY),
         "a numeric month/day format reads two ways (03/04 is March 4 or April 3). In prose write the month "
         "as a word (Intl month: 'short'); for data use ISO yyyy-MM-dd"),
    Rule("D4", "?",
         re.compile(r"""month\s*:\s*["'](?:2-digit|numeric)["']"""),
         "Intl with a numeric month prints 01/02-style dates: fine for data, ambiguous in prose. "
         "Use month: 'short' or 'long' where people read it"),
    Rule("D5", "?",
         re.compile(r"""\.toLocaleDateString\(\s*\)|\.toLocaleString\(\s*\)"""),
         "no locale and no options: the format, the order and (for toLocaleString) the zone are whatever "
         "the machine running it has, and the server renders it differently from the browser"),
    Rule("D6", "✗",
         re.compile(r"""\.setMonth\(\s*[\w.$]+\.getMonth\(\)\s*[+\-]"""),
         "setMonth overflows: Jan 31 + 1 month is Mar 3. Clamp to the last day of the target month "
         "(date-fns addMonths does)"),
    Rule("D7", "?",
         re.compile(r"""\b86_?400_?000\b|\b24\s*\*\s*60\s*\*\s*60\s*\*\s*1000\b"""
                    r"""|\b1000\s*\*\s*60\s*\*\s*60\s*\*\s*24\b|\b60\s*\*\s*60\s*\*\s*24\s*\*\s*1000\b"""),
         "a day as 86,400,000 ms is 23 or 25 hours twice a year (daylight saving). Fine for a duration; "
         "for 'tomorrow' or 'in 3 days' add calendar days (setDate(d + n), date-fns addDays)"),
    Rule("D8", "?",
         re.compile(r"""\bformatDistance(?:ToNow|Strict)?\(|\.fromNow\(\)|\.toNow\(\)"""
                    r"""|new\s+Intl\.RelativeTimeFormat\b|\.toRelative\("""),
         "a relative label ('3 minutes ago'): check that something re-renders it when it would change, "
         "and that the absolute date, time and zone are in its title or a <time dateTime>"),
    Rule("D9", "✗",
         re.compile(r"""new\s+Date\(\s*[\w.$]*(?:target|currentTarget)\.value\s*\)"""
                    r"""|Date\.parse\(\s*[\w.$]*(?:target|currentTarget)\.value\s*\)"""),
         "what a person typed goes straight to new Date(): 'fri 3pm' is Invalid Date and '03/04' is "
         "read the American way everywhere. Parse with a real parser (chrono-node) and show the reading "
         "back in words"),
    Rule("D10", "✗",
         re.compile(r"""<time\b(?![^>]*\b(?:dateTime|datetime)\s*=)[^>]*>"""),
         "<time> without dateTime: machines (and the relative-label updater) can't read the instant"),
    Rule("D11", "?",
         re.compile(r"""type\s*=\s*\{?\s*["']datetime-local["']"""),
         "datetime-local has no zone: make sure the zone it is read in is shown beside it and stored with it"),
    Rule("D12", "?",
         re.compile(r"""\.toLocaleTimeString\((?![^)]*timeZoneName)[^)]*\)"""),
         "a time with no zone named: if anyone else reads it (a meeting, a deadline, a log line), "
         "add timeZoneName or show the zone beside it"),
]


@dataclass
class Finding:
    code: str
    severity: str
    path: str
    line: int
    text: str
    message: str


def _files(root: Path):
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*")):
        if p.suffix in EXTENSIONS and p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS):
            yield p


def _is_test(path: Path) -> bool:
    name = path.name
    return any(t in name for t in (".test.", ".spec.", ".stories.")) or bool({"__tests__", "test", "tests", "e2e"} & set(path.parts))


def scan_text(text: str, path: str = "<text>") -> list[Finding]:
    lines = text.splitlines()
    out: list[Finding] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*", "#")):
            continue
        if OK_MARK.search(line) or (i > 0 and OK_MARK.search(lines[i - 1])):
            continue
        utc = bool(EXPLICIT_UTC.search(line))
        hit_d2 = False
        for rule in RULES:
            if utc and rule.code in QUIET_ON_UTC:
                continue
            if rule.code == "D2b" and hit_d2:
                continue
            if rule.pattern.search(line):
                hit_d2 = hit_d2 or rule.code == "D2"
                out.append(Finding(rule.code, rule.severity, path, i + 1, stripped[:160], rule.message))
    return out


def scan(root: Path, include_tests: bool = False) -> list[Finding]:
    findings: list[Finding] = []
    for f in _files(root):
        if not include_tests and _is_test(f):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = str(f.relative_to(root)) if root.is_dir() else str(f)
        findings.extend(scan_text(text, rel))
    return findings


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    unknown = flags - {"--json", "--include-tests"}
    if len(args) != 1 or unknown:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    root = Path(args[0])
    if not root.exists():
        print(f"no such path: {root}", file=sys.stderr)
        return 2
    findings = scan(root, include_tests="--include-tests" in flags)
    errors = sum(f.severity == "✗" for f in findings)
    if "--json" in flags:
        print(json.dumps({"errors": errors, "reviews": len(findings) - errors,
                          "findings": [asdict(f) for f in findings]}, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f.severity} {f.code} {f.path}:{f.line}  {f.text}\n      {f.message}")
        print(f"\n{errors} ✗ (almost certainly wrong), {len(findings) - errors} ? (read in context)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
