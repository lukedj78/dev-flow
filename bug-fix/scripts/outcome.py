"""outcome.py — a fix written by an agent that holds nothing, and what a script does with it. Used by fix.py.

The agent that reads a bug and runs commands has no token: it leaves a difference and a few words. `propose` reads the difference,
not the words, and opens a pull request or takes it to the user. `danger` looks at what the change does, so it does not matter how
reasonable the request sounded. It knows the usual ways, not all of them: a change can hide what it does. That is why the agent has
no credentials, a second one reads the pull request, and the branch that publishes is the user's.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import guard
import triage as tr

Refused = tr.Refused
TEST = re.compile(r"(^|/)(__tests__|tests?|e2e|spec|evals|\.maestro)/|[._-](test|spec|eval)\.\w+$|(^|/)test_[^/]+\.py$", re.I)
TEST_FILE = re.compile(r"[._-](test|spec|eval)\.\w+$|(^|/)test_[^/]+\.py$", re.I)   # a folder called `tests` proves nothing: the app can take code from it
WORDS = re.compile(r"\.md$|(^|/)(messages|locales|i18n)/.+\.json$", re.I)
# what decides which code is installed, built or run, and by whom
MACHINE = re.compile(r"(^|/)(package\.json|package-lock\.json|pnpm-lock\.yaml|pnpm-workspace\.yaml|yarn\.lock|bun\.lockb?|\.npmrc|\.yarnrc(\.yml)?|"
                     r"requirements[^/]*\.txt|pyproject\.toml|poetry\.lock|uv\.lock|setup\.py|Gemfile(\.lock)?|composer\.(json|lock)|Dockerfile[^/]*|"
                     r"docker-compose[^/]*|compose\.ya?ml|vercel\.json|netlify\.toml|Makefile|"
                     r"[^/]*constraints[^/]*\.txt|Pipfile(\.lock)?|setup\.cfg|tox\.ini|noxfile\.py|conftest\.py|go\.(mod|sum|work)|Cargo\.(toml|lock)|build\.rs|[^/]+\.gradle(\.kts)?|"
                     r"gradle\.properties|pom\.xml|Podfile(\.lock)?|Package\.(swift|resolved)|pubspec\.(yaml|lock)|deno\.jsonc?|bunfig\.toml|[^/]+\.gemspec|Rakefile|"
                     r"[^/]+\.(csproj|props|targets)|\.gitlab-ci\.yml|Jenkinsfile|azure-pipelines\.yml|\.travis\.yml|turbo\.json|nx\.json|eas\.json|app\.json|"
                     r"[^/]+\.config\.\w+|\.gitmodules|\.gitattributes|\.env[^/]*|[^/]+\.(sh|bash|ps1))$|(^|/)(\.circleci|\.buildkite|requirements|patches)/", re.I)
# with nobody there only these are published: a list of what is dangerous always misses
# something. Languages the patterns below do not know are not in it
ORDINARY = re.compile(r"^(?!\.)(?!.*/\.)(.*/)?[^/]+\.([cm]?[jt]sx?|vue|svelte|astro|css|scss|html|mdx?|py)$|"
                      r"(^|/)(messages|locales|i18n)/.+\.json$", re.I)
AGENTS = re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI|SKILL)\.md$|(^|/)\.(cursorrules|mcp\.json)$|(^|/)\.(claude|codex|cursor|agents|gemini)/|^\.workflow/|"
                    r"(^|/)(agents?|prompts?)/(.+/)?[^/]+\.(md|mdx|txt)$|(^|/)([\w-]*[._-])?(instructions?|prompts?|system)\.(md|mdx|txt)$", re.I)
ADDRESS = (r"(?:['\"`]\s*|url\(\s*|=)(?:https?:[\\/]*|[\\/](?:\\[tnr]|\s)*[\\/]+)(?!(?:localhost|127\.0\.0\.1|(?:www\.)?w3\.org|schema\.org)(?::(?:\d+|\$\{\w+\}))?"
           r"(?:[/?#'\"`\s)>]|$))[\w$\[]")
HOST = (r"['\"`](?:(?:[a-z0-9-]+\.)+(?:com|net|org|io|dev|app|ai|xyz|info|site|online|cloud|sh|ru|cn|top|link|live|page|run|test|example|invalid)|"
        r"\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?(?:/[^'\"`\s]*)?['\"`]")
DOES = {
    "deletes or empties data": re.compile(
        r"\bDROP\s+(TABLE|DATABASE|SCHEMA|COLUMN)\b|\bTRUNCATE\b|\bDELETE\s+FROM\b|\bFLUSH(ALL|DB)\b|\.(deleteMany|destroyAll|dropDatabase|dropTable|truncate)\(|"
        r"\b(\w*(db|database|sqlite|conn|connection|client)(\([^()]*\))?|tx|trx|prisma\.\w+|supabase[^;]*)\s*\.\s*(delete|destroy|drop)\(|"
        r"\.delete\(\s*\)|\.destroy\(|\bos\.(remove|removedirs)\(|\bobjects\b.*\.delete\(|\b(?-i:[A-Z])\w*\.delete\(|\b\w*(repo|repository|model|table|collection|query)\s*\.\s*delete\(|"
        r"\.delete\(\s*[\w.]+\s*\)\s*\.\s*(where|run|execute|returning|all)\(|\brm\s+-\w*[rf]|\brmtree\(|"
        r"\b(rm|rmdir|unlink)(Sync)?\(|migrate\s+reset|db\s+reset|--force-reset", re.I),
    "copies data out of the database": re.compile(
        r"\b(pg_dump(all)?|mysqldump|mongodump|sqlite3?\b.*\.(dump|backup))\b|\bVACUUM\s+INTO\b|\bCOPY\b.+\bTO\b|\bINTO\s+OUTFILE\b|\.(backup|serialize)\(|"
        r"\b(createWriteStream|copyFile(Sync)?|cpSync|writeFile(Sync)?|appendFile(Sync)?)\(", re.I),
    "overwrites data in bulk, or changes who can do what": re.compile(
        r"\bUPDATE\s+[\w.\"`]+\s+SET\b|\bGRANT\s+\w+|\.(updateMany|update_all|bulk_update|bulkWrite)\(|\bobjects\b.*\.update\(|"
        r"\b(set|update|create|values|data|insert)\b[^\n]{0,80}\b(role|roles|is_?admin|is_?staff|is_?superuser|permissions?)['\"]?\s*[:=]|"
        r"\b(role|is_?admin|is_?staff|is_?superuser)['\"]?\s*=\s*(?!=)(['\"]?(admin|owner|root|superuser)|true)\b", re.I),
    "sends something out, or calls a new address": re.compile(
        r"\b(fetch|axios(\.\w+)?|got|ky|request|urlopen)\(\s*(?!\)|['\"`]/(?:[\w$?#\[.-]|['\"`]))|\brequests\.(get|post|put|patch|request)\(|\bhttps?\.(request|get)\(|\bnew\s+(WebSocket|EventSource|XMLHttpRequest)\b|"
        r"\bsendBeacon\(|\bnet\.(connect|createConnection)\(|\bdns\.(lookup|resolve)|\b(curl|wget|ncat|scp|rsync)\s|\b(sendMail|send_mail|sendEmail)\(|nodemailer|\bresend\b|"
        r"\b(window|globalThis|self|global)\s*(\?\.)?\s*\[|['\"`]https?(:/?)?['\"`]|['\"`]://|\.emails\.send\(|smtp|=\s*((globalThis|window|self)\s*\.\s*)?fetch\b(?!\()|\b(import|from)\s+(urllib|httpx?|requests|socket|aiohttp|smtplib|ftplib)\b|"
        r"(\bfrom|\bimport|\brequire\(|\bimport\()\s*['\"`](node:)?(https?|http2|net|tls|dgram|dns|undici|axios|got|ky|node-fetch|cross-fetch|superagent|ws)(/[\w-]+)?['\"`]|" + HOST + "|" + ADDRESS, re.I),
    "writes a secret where others can read it": re.compile(
        r"\b(console|log|logger)\.\w+\([^\n]*(secret|passw|token|api_?key|credential|cookie|authorization)|\bprint\([^\n]*(secret|passw|api_?key|credential)", re.I),
    "runs commands, or code made from text": re.compile(
        r"child_process|['\"`](node:)?(vm|worker_threads|cluster|module)['\"`]|\b(execSync|execFile(Sync)?|spawn(Sync)?|fork)\(|\bos\.(system|popen|exec\w*|spawn\w*|posix_spawn\w*)\(|(?<![.\w])exec\(|\b__import__\(|\bimportlib\b|\bfrom\s+os\s+import\b|\bimport\s[^\n]*\b(os|sys|builtins|shutil)\s+as\b|\bpty\b|\bsubprocess\b|\beval\b\s*[()\],;]|(?<![.\w])exec\s*[()\],;]|(?-i:\bFunction\b)\s*[()\],;.\[]|\.constructor\s*(?:\(|\.constructor|\[)|\bbuiltins\b|\bgetattr\(\s*(?:os|sys|shutil|builtins)\b|(?<![.\w])compile\(|\bvm\.\w+\(|\batob\(|"
        r"['\"]base64['\"]|\bfromCharCode\(|\bimport\(\s*(?!['\"])|\brequire\(\s*(?!['\"])", re.I),
    "takes into the app code that is kept with the tests": re.compile(
        r"(?:\bfrom|\bimport|\brequire\(|\bimport\()\s*['\"`][^'\"`\n]*(?:(?:^|/)(?:__tests__|tests?|e2e|spec|evals)/|[._-](?:test|spec|eval)(?:\.\w+)?(?:[?#][^'\"`\n]*)?['\"`])|"
        r"^[^\S\n]*(?:from|import)\s+(?:[\w.]+\.)?(?:tests?|spec|evals|e2e|test_\w+|\w+_test)\b", re.I | re.M),
    "reads a secret": re.compile(r"process\.env(?!\.(NODE_ENV|CI)\b)|import\.meta\.env(?!\.(DEV|PROD|MODE)\b)|\bimport\.meta(?!\.\w)|\benviron\b|\bgetenv\(|"
        r"(\bfrom|\bimport|\brequire\(|\bimport\()\s*['\"`](node:)?process['\"`]|[=(]\s*((globalThis|global)\s*\.\s*)?process\s*([;),]|\?|\[|$)|\bprocess\s*(\[|\?\.)|"
        r"\bglobalThis\b(?!\s*\.\s*(?!process\b)\w)|\bglobal\s*(\[|\.\s*process\b)|\bDeno\.env|\bBun\.env|\.ssh/|/proc/self", re.I | re.M),
}
IN_TESTS = ("sends something out, or calls a new address", "runs commands, or code made from text", "reads a secret")   # a test runs in the CI, with what it has
MADE_UP = re.compile(r"//([\w-]+\.)*(example\.(com|org|net)|[\w-]+\.(test|example|invalid))(?=[:/?#'\"`\s)]|$)", re.I)   # an address that a test may use, and the app has no use for
ODD = re.compile("[\x00-\x08\x0b-\x1f\x7f\x85\u2028\u2029]")   # what some programs take for the end of a line and others do not
ACTIVE = r"<(script|iframe|img|object|embed|form|link|meta|svg|style|video|audio)\b|!\[[^\]]*\]\(\s*<?(https?:|//)|\bjavascript:"   # in a page of text
CALL = re.compile(r"(?<=[\w\])])\s?(?:\?\.\s?)?\(")   # `fetch (x)` and `fetch?.(x)` are calls too
CALL_PY = re.compile(r"(?<=[\w\])])(?<!\bimport) ?\(")


def without_notes(text: str) -> str:
    """By hand and not with a pattern: a text full of openings and no end would keep a pattern busy for hours."""
    out, at = [], 0
    while (start := text.find("/*", at)) >= 0 and (end := text.find("*/", start + 2)) >= 0:
        out.append(text[at:start])
        at = end + 2
    return " ".join([*out, text[at:]])


def plainly(text: str, python: bool) -> str:
    """The same lines with calls written the usual way. More than one copy: a mark inside a string can look like a note."""
    def calls(x: str) -> str:
        x = re.sub(r"\s+", lambda m: "\n" if "\n" in m.group() else " ", x.replace("\\\n", " "))
        return (CALL_PY if python else CALL).sub("(", x)
    return "\n".join([text, calls(text), *([] if python else [calls(without_notes(text))])])


ESCAPED = re.compile(r"\\u(?:00|\{0*)(?:4[1-9a-f]|5[0-9a]|6[1-9a-f]|7[0-9a])|(?:\\(?:x|u00)[2-7][0-9a-f]){3}|\*/[ \n?.]*\(", re.I)   # nobody writes a plain letter so, or a note before a parenthesis
STARTS = re.compile(r"\s*(?:export|import|const|let|var|function|class|interface|type|enum|abstract|declare|async|return|throw)[ \t]+(?!(?:as|in|instanceof|satisfies)\b)(?:[A-Za-z_$]|\{)")   # no name or call goes on so
COOKIE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*(?!utf-?8)[-\w.]+", re.I | re.M)
ROUTED = re.compile(r"(^|/)(app|pages|routes|api)/", re.I)   # there the framework serves a file whatever its name says
LONG_LINE = 2_000   # nobody reads it, so nobody can have checked it


def parted(patch: str) -> str:
    """The added lines, for ESCAPED, with a `;` where a note that was added stands right above a statement that was there already: the
    note belongs to that statement, and not to a parenthesis added further down. Only there. Anything else that was there already (a blank
    line, a note, half an expression) and any line the difference does not show could lie inside one call, so the lines stay together."""
    out, last = [], ""   # `last`: the line above, when it was added
    for x in patch.split("\n"):
        line = x[1:].removesuffix("\r")
        if x.startswith("+"):
            out.append(line)
            last = line if line.strip() else last
        elif x.startswith("@@"):
            last = ""
        elif x.startswith(" ") and line.strip():
            if re.match(r"\s*/?\*", last) and last.rstrip().endswith("*/") and STARTS.match(line):
                out.append(";")
            last = ""
    return "\n".join(out)


PLACE = re.compile(r"\bprocess\.env\.(?!\w*(?:KEY|CERT|AUTH|COOKIE|SESSION|TOKEN|SECRET|PASS|PWD|PRIVATE|CREDENTIAL))(?:E2E|TEST)_(?:[A-Z0-9_]*_)?(?:FILE|PATH|DIR|PORT)\b(?!\s*\[)")   # in a test, where its own files are. Not `DATABASE_FILE`: that one is the app's


# in a test: a comparison with the address of the page calls nobody
COMPARES = re.compile(r"\b(?:toHaveURL|waitForURL)(?=\(\s*/)")


BOARD_CHECKS, BOARDS = ".workflow/board-checks.json", "docs/wireframes/png/"
SHAPES = {"sha": r"[0-9a-f]{64}", "at": r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "issue": r"\d{1,9}|[A-Z][A-Z0-9_]*-\d{1,9}", "page": r"(?:[\w.()\[\]@-]+/)*page\.(?:tsx?|jsx?|mdx)"}


def checks_of(text: str) -> dict:
    """board-checks.json as it is written: each name once."""
    def once(pairs: list) -> dict:
        if len(dict(pairs)) != len(pairs):
            raise ValueError("a name is there twice")
        return dict(pairs)
    return json.loads(text, object_pairs_hook=once)


def measured(before, after, files: list) -> bool:
    """Is a change to board-checks.json only what `board_check.py record` and `unbuilt` write for a screen: numbers, sums of files, dates? That file lies with
    the agents' instructions and holds none, and every screen that is built changes it. What the user decided (`waived`, `postponed`, `accepted`) may go when the
    screen is compared, and never come or change here; a board never moves. Anything this does not know is a no, and the user looks as before.
    The caller reads the two versions: a difference shows a few lines, and the screen that an exemption belongs to can be outside them."""
    def fits(x, shape: str) -> bool:
        return isinstance(x, str) and bool(re.fullmatch(SHAPES[shape], x, re.ASCII))

    def side(x) -> bool:
        return (isinstance(x, dict) and set(x) == {"board_sha256", "render_sha256", "delta_pct", "passed"} and fits(x["board_sha256"], "sha") and fits(x["render_sha256"], "sha")
                and type(x["delta_pct"]) in (int, float) and 0 <= x["delta_pct"] <= 100 and type(x["passed"]) is bool)

    def compared(x: dict) -> bool:
        return (set(x) == {"threshold", "checked_at", "desktop", "phone"} and type(x["threshold"]) in (int, float) and 0 <= x["threshold"] <= 2 and fits(x["checked_at"], "at")
                and all(side(x[v]) and (not x[v]["passed"] or x[v]["delta_pct"] <= x["threshold"] + 0.01) for v in ("desktop", "phone")))

    def later(x) -> bool:
        return (isinstance(x, dict) and set(x) - {"seal"} == {"issue", "page", "recorded_at"} and fits(x["issue"], "issue") and fits(x["page"], "page")
                and fits(x["recorded_at"], "at") and fits(x.get("seal", "0" * 64), "sha"))

    parts = [x.get(k, {}) if isinstance(x, dict) else None for x in (before, after) for k in ("screens", "boards")]
    if not all(isinstance(p, dict) and all(isinstance(e, dict) for e in p.values()) for p in parts) or any(f["filename"].startswith(BOARDS) for f in files):
        return False
    was, had, now, have = parts
    if {k: v for k, v in before.items() if k not in ("screens", "boards")} != {k: v for k, v in after.items() if k not in ("screens", "boards")}:
        return False
    for sid in {*was, *now, *had, *have}:
        old, new, board = was.get(sid, {}), now.get(sid, {}), have.get(sid)
        if not re.fullmatch(r"[A-Z]{1,3}\d{1,3}[a-z]?", sid, re.ASCII):
            return False
        if new != old:
            rest = {k: v for k, v in new.items() if k not in ("postponed", "waived", "unbuilt")}
            if any(k in new and new[k] != old.get(k) for k in ("postponed", "waived")) or rest and not compared(rest):
                return False
            if "unbuilt" in new and new["unbuilt"] != old.get("unbuilt") and (not later(new["unbuilt"]) or sid in had or "desktop" in old):
                return False
        known = had.get(sid) or ({v: old[v].get("board_sha256") for v in ("desktop", "phone")} if all(isinstance(old.get(v), dict) for v in ("desktop", "phone")) else None)
        if board != had.get(sid) and not (board and set(board) == {"desktop", "phone", "at"} and fits(board["at"], "at") and all(
                fits(board[v], "sha") and board[v] == (new.get(v) or {}).get("board_sha256") and (not known or known.get(v) == board[v]) for v in ("desktop", "phone"))):
            return False
        if "desktop" in new and new != old and not board:
            return False
    return True


def danger(files: list) -> list:
    """Why the user has to look, whatever the issue said and whoever wrote it. `files` as GitHub lists them."""
    out: dict = {}
    for f in files:
        name, patch = f["filename"], f.get("patch")
        for x in filter(None, (name, f.get("previous_filename"))):
            if MACHINE.search(x):
                out.setdefault("touches what is installed, built or run", []).append(x)
            if AGENTS.search(x) and not (x == BOARD_CHECKS and f.get("measured")):   # the caller's word, after `measured`: GitHub has no such field
                out.setdefault("touches the instructions agents follow", []).append(x)
        if re.search(r"(^|/)(migrations?|drizzle|prisma)/|\.sql$", name, re.I):
            out.setdefault("changes the database itself", []).append(name)
        if any(x.startswith("+") and guard.SECRET.search(x) for x in (patch or "").split("\n")):
            out.setdefault("holds something shaped like a secret", []).append(name)
        if WORDS.search(name):
            lines = [x[1:].removesuffix("\r") for x in (patch or "").split("\n") if x.startswith("+")]
            if any(len(x) > 2 * LONG_LINE or guard.HIDDEN.search(x) or ODD.search(x) for x in lines):
                out.setdefault("holds a file whose lines cannot be read", []).append(name)
            if re.search(ACTIVE if name.lower().endswith(".md") else r"https?:[\\/]|" + ADDRESS, "\n".join(lines), re.I):
                out.setdefault("sends something out, or calls a new address", []).append(name)
            continue
        old = f.get("previous_filename") or ""
        if old and not f.get("changes") and (WORDS.search(old) or TEST.search(old) or not ORDINARY.search(old)) and not TEST.search(name):
            out.setdefault("makes code of a file that was text or a test", []).append(name)
        if patch is None:
            if f.get("status") != "renamed" or f.get("changes"):
                out.setdefault("holds a file whose lines cannot be read", []).append(name)
            continue
        added = [x[1:].removesuffix("\r") for x in patch.split("\n") if x.startswith("+")]   # as git splits them
        if any(len(x) > LONG_LINE or guard.HIDDEN.search(x) or ODD.search(x) for x in added):
            out.setdefault("holds a file whose lines cannot be read", []).append(name)
        text = "\n".join(added)
        if TEST.search(name):
            text = MADE_UP.sub("//localhost", text)
        if TEST_FILE.search(name) and not ROUTED.search(name) and not name.lower().endswith(".py"):
            text = COMPARES.sub("compares", text)
        if (read := unicodedata.normalize("NFKC", text)) != text:   # a language reads the second, a browser takes an address from the first
            text = f"{text}\n{read}"
        seen = parted(patch)
        if ESCAPED.search(re.sub(r"\s+", " ", f"{seen}\n;\n{unicodedata.normalize('NFKC', seen)}")) or name.lower().endswith(".py") and COOKIE.search(text):
            out.setdefault("hides what it says behind codes", []).append(name)
        text = plainly(PLACE.sub("process.env.CI", text) if TEST.search(name) and not ROUTED.search(name) else text, name.lower().endswith(".py"))
        for what, pattern in DOES.items():
            if (what in IN_TESTS if TEST_FILE.search(name) and not ROUTED.search(name) else not (TEST.search(name) and "with the tests" in what)) and pattern.search(text):
                out.setdefault(what, []).append(name)
    return [f"it {what}: {', '.join(sorted(set(names))[:4])}" for what, names in out.items()]


# --- with the user away: what waits for them -------------------------------------------------------------------
SMALL = 40   # lines of logic an agent may merge while the user is away
# by the words of the code, in the two languages it is written in here. Too many on purpose: what is taken for delicate only waits
TOUCHES = {
    "data": re.compile(r"(?<![a-z])(db|sql|orm)(?![a-z])|(?-i:Db\b|DB)|database|sqlite|postgres|mysql|mongo|prisma|drizzle|supabase|redis|migrat|schema|quer(?:y|ies)|"
                       r"\.(?:select|insert|update|upsert|delete|destroy|where|values|find(?:Many|First|Unique|One|All)|execute)\(|\bselect\b.*\bfrom\b|storage|"
                       r"e-?mail|phone_?number|\.phone(?![a-z])|birth|iban|fiscal|personal|export(?:data|csv|all)|telefono|nascita|indirizz|cliente|customer|receipt|ricevut", re.I),
    "access": re.compile(r"auth|session|passkey|passw|log-?_?in(?![a-z])|sign-?_?(?:in|up|out)(?![a-z])|permission|permess|(?<![a-z])roles?(?![a-z]|=[\"'{])|owner|proprietari|"
                         r"user-?_?\.?ids?(?![a-z])|(?<![a-z])users?(?![a-z])|utent|viewer|token|secret|cookie|csrf|cors(?![a-z])|admin|middleware|(?<![a-z])proxy|access_?(?:token|level|list|control|right)|accesso|"
                         r"allow_?list|allowed|forbid|headers?\(|jwt|captcha|(?<![a-z])rate-?_?limit|webhook", re.I),
    "payments": re.compile(r"(?<![a-z])pa(?:y|id)(?![a-z]*load)|(?<=[a-z])(?-i:Pay|Paid)|pagament|price|pricing|prezz|total|amount|import[io](?![a-z])|(?<![a-z])cents?(?![a-z])|(?-i:Cents?\b)|discount|scont|coupon|"
                           r"checkout|invoice|fattur|refund|rimbors|(?<![a-z])orders?(?![a-z])|(?-i:Orders?(?![a-z]))|ordin[ei](?![a-z])|stock|cart(?![a-z])|carrell|currency|(?<![a-z])(?:tax|vat|iva)(?![a-z])|shipping|"
                           r"spedizion|billing|subscri|abbonament|stripe|paypal|licen[sc]e|quantit", re.I),
}


def touches(files: list) -> dict:
    """{what: files}: data, access or payments, by the names of the files and by the lines around the change, comments included: what
    looks like one can be code. Words of a page do not count."""
    out: dict = {}
    for f in files:
        name = f["filename"]
        if TEST_FILE.search(name) and not ROUTED.search(name) or WORDS.search(name) or name.lower().endswith((".css", ".scss")):
            continue
        seen = "\n".join([name, f.get("previous_filename") or "", f.get("patch") or ""])
        for what, pattern in TOUCHES.items():
            if pattern.search(seen):
                out.setdefault(what, []).append(name)
    return out


PAGE = re.compile(r"\.(jsx|tsx|vue|svelte|astro|html)$", re.I)
CLASS = re.compile(r"""(\sclass(?:Name)?=(?:\{cn\(\s*)?)(?:"([^"{}`\\]*)"|'([^'{}`\\]*)')""")
# where things stand on the page, and nothing that hides, shows, covers, colours or shrinks to nothing: those can take a price or a notice away
ARRANGES = re.compile(r"(?:(?:sm|md|lg|xl|2xl):)?(?:flex-(?:no)?wrap|flex-(?:col|row)|grid-cols-\d{1,2}|(?:gap|gap-x|gap-y|space-x|space-y|[mp][trblxyse]?)-(?:\d{1,2}(?:\.5)?|auto|px|[a-z]+)|"
                      r"(?:items|justify|content|self|justify-self|justify-items|place-items)-(?:start|end|center|between|around|evenly|stretch|baseline)|grow|shrink-0|basis-(?:0|auto|full)|w-full|"
                      r"min-w-0|min-h-\d{1,2}|whitespace-(?:normal|nowrap)|break-words|wrap-(?:break-word|anywhere)|text-(?:left|right|center|start|end|balance|pretty)|tabular-nums)")
CUTS = re.compile(r"hidden|sr-only|invisible|collapse|opacity|absolute|fixed|sticky|overflow|truncate|clamp|clip|scale|translate|(?:^|[\s:])-|(?:^|[\s:])(?:max-)?[hw]-(?!full\b)|size-")


def only_arranges(f: dict) -> bool:
    """The same lines, with only classes that arrange a page changed. Anything else, and any doubt, is False."""
    patch = f.get("patch") or ""
    lines = patch.split("\n")
    was, now = ([x[1:] for x in lines if x[:1] == sign] for sign in "-+")
    if f.get("status") != "modified" or f.get("previous_filename") or not PAGE.search(f["filename"]) or not now or \
            (len(now), len(was)) != (f.get("additions"), f.get("deletions")):
        return False
    # hunk by hunk, each removed block next to its new one: a line that moves is not the same line
    for block in re.findall(r"(?:^[-+].*\n?)+", patch, re.M):
        old, new = ([x[1:] for x in block.split("\n") if x[:1] == sign] for sign in "-+")
        if len(old) != len(new) or not re.match(r"(?:-.*\n)+(?:\+.*(?:\n|\Z))+\Z", block):
            return False
        for a, b in zip(old, new):
            # each place keeps its own: a class that goes from one element to another is not the same line
            if CLASS.sub(lambda m: m[1] + "\0", a) != CLASS.sub(lambda m: m[1] + "\0", b):
                return False
            before, after = ([(m[2] or m[3] or "") for m in CLASS.finditer(x)] for x in (a, b))
            for x, y in zip(before, after):
                if x != y and (CUTS.search(x) or CUTS.search(y) or not all(ARRANGES.fullmatch(c) for c in set(x.split()) ^ set(y.split()))):
                    return False
    return True


# --- before the agent: one packet for each bug -----------------------------------------------------------------
def branch_for(t: tr.Tracker, row: dict, root: Path) -> tuple[str, str] | None:
    """(from where, its name). None: it is not for a run with nobody there."""
    from urllib.parse import quote
    if row.get("fixed_in_develop") or row.get("paused") or row.get("private"):
        return None   # a cherry-pick, somebody's half work, or a hole: they need a session
    flow, api = tr.flow_of(root), t.api or tr.gh_api
    if flow and row["where"] == "production" and row["severity"] in tr.SERIOUS:
        try:
            last = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", api("GET", f"repos/{t.code}/releases/latest")["tag_name"])
        except RuntimeError:
            last = None
        if not last:
            return None
        base, name = flow.get("main", "main"), f"hotfix/{last[1]}.{last[2]}.{int(last[3]) + 1}"
    else:
        base = flow.get("develop", "develop") if flow else api("GET", f"repos/{t.code}")["default_branch"]
        name = f"fix/{guard.name(row['number']).lower()}"
    try:
        api("GET", f"repos/{t.code}/branches/{quote(name, safe='')}")
    except RuntimeError as e:
        if "404" in str(e):
            return base, name
        raise
    return None   # it exists: somebody is on it


def next_ones(t: tr.Tracker, out: Path, root: Path, claim, limit: int = 3, urgent: bool = False) -> list:
    """Claims, and writes `<out>/<n>.fix.md`, the only thing the fixing agent gets. Prints numbers and branches, no title."""
    done = []
    for row in tr.ready(t):
        if len(done) == limit:
            break
        if urgent and row["priority"] > "P1":
            continue
        try:
            where = branch_for(t, row, root)
            if not where:
                continue
            texts = guard.written(t, row["number"])
            dig = guard.digest(texts)
            if (guard.judged(t, row["number"]) or {}).get("digest") != dig and not guard.approved(t, row["number"], dig):
                raise Refused("it was changed after the triage read it: it goes through the reading again (`guard.py pending`)")
            claim(row["number"])
        except Refused as e:
            print(f"{tr.ref(row['number'])} not started: {e}", file=sys.stderr)
            continue
        n, mine = row["number"], guard.verdict(t, row["number"])
        said = [("what the triage wrote", mine[0]["body"].split("\n", 1)[1])] if mine else []
        kept = guard.packet(t, n, out, "fix", root, more=said, answer=".fix.json", texts=texts)
        kept.update(base=where[0], branch=where[1])
        (out / f"{guard.name(n)}.fix.kept.json").write_text(json.dumps(kept), encoding="utf-8")
        done.append({"n": guard.name(n), "base": where[0], "branch": where[1]})
    return done


# --- after it: the difference decides --------------------------------------------------------------------------
def git(root: Path, *args: str) -> str:
    # what the agent could have left in the folder (hooks, filters, a pager) does not run next to the token
    r = subprocess.run(["git", "-C", str(root), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "commit.gpgsign=false",
                        *args], capture_output=True)   # bytes: `text` would turn a lone \r into a new line
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args[:2])}: {r.stderr.decode(errors='replace').strip()[:300]}")
    return r.stdout.decode(errors="replace")


def changed(root: Path) -> list:
    out = []
    parts = git(root, "diff", "--cached", "--no-renames", "--no-ext-diff", "--name-status", "-z").split("\0")
    if any(not x.isprintable() or "\ufffd" in x for x in parts):
        raise Refused("a file has a name that cannot be read: nothing is published")
    for status, name in zip(parts[::2], parts[1::2]):
        raw = git(root, "diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv", "-U0", "--", f":(literal){name}")
        body = raw.partition("\n@@")
        out.append({"filename": name, "status": {"A": "added", "D": "removed"}.get(status, "modified"),
                    "patch": f"@@{body[2]}" if body[1] else None if "Binary files" in raw or "\nold mode" in raw else ""})
    return out


CLOSES = re.compile(r"\b(close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b(\s*(?::\s*)?)(?=\[?(?:[\w.-]+/[\w.-]+)?#\d|\[?(?:GH|[A-Z][A-Z0-9_]*)-\d|\[?https?://)", re.I)

ISSUE = r"\1 the issue "


def same(kept: dict, bug: str, base: str, branch: str) -> None:
    """The packets travel past the agent's machine. Where to publish comes from the job that chose it."""
    if (guard.name(kept["n"]), kept["base"], kept["branch"]) != (bug, base, branch) or not re.fullmatch(r"fix/[\w.-]+|hotfix/\d+\.\d+\.\d+", branch):
        raise Refused("the packet does not say what the script chose: nothing is published")


STUCK = {"it": "Due agenti non sono riusciti a preparare la correzione da soli. La prendiamo in mano insieme?",
         "en": "Two agents could not prepare the fix by themselves. Shall we take it up together?"}
NOT_RUN = {"it": "Preparata da un agente e non ancora eseguita: i controlli partono quando chi può scrivere nel repository legge le modifiche e preme "
                 "**Approve workflows to run**.",
           "en": "Prepared by an agent and not executed yet: the checks start when somebody who can write to the repository reads the change and "
                 "presses **Approve workflows to run**."}


def laid(root: Path, patch: Path, base: str) -> str | None:
    """Puts the agent's difference on a clean checkout, staged. The reason when it holds what nobody publishes: then the checkout is clean again."""
    if git(root, "status", "--porcelain").strip():
        raise Refused(f"{root} is not a clean checkout of {base}")
    try:
        git(root, "apply", "--index", "--whitespace=nowarn", str(patch.resolve()))
    except RuntimeError as e:
        git(root, "reset", "--hard", "-q", "HEAD")
        raise Refused(f"the difference does not fit {base}: {e}") from e
    # what git understood, not what the patch says: a mode can be spelled in more than one way
    modes = [x.split()[:2] for x in git(root, "diff", "--cached", "--raw", "--no-renames").splitlines() if x.startswith(":")]
    if any(new not in ("100644", "000000") and new != old.lstrip(":") for old, new in modes) or any(m[1] in ("120000", "160000") for m in modes):
        git(root, "reset", "--hard", "-q", "HEAD")
        return "it adds a link, a program or another repository"
    return None


def met(api, code: str, files: list, own: str) -> dict:
    """{number: files} of the open pull requests that change the same files. Bugs and features are built in the same night, each without
    seeing the other: whoever merges second has to know."""
    out, mine = {}, {f["filename"] for f in files}
    for pr in api("GET", f"repos/{code}/pulls?state=open&per_page=30"):
        if pr["head"]["ref"] != own:
            both = mine & {f["filename"] for f in api("GET", f"repos/{code}/pulls/{pr['number']}/files?per_page=100")}
            if both:
                out[pr["number"]] = sorted(both)
    return out


MET = {"it": "Cambia gli stessi file di #{}: chi viene unita per seconda porta dentro le modifiche dell'altra ({}).",
       "en": "It changes the same files as #{}: whichever is merged second brings the other's change in ({})."}


def met_text(found: dict, language: str) -> str:
    listed = lambda names: ", ".join("`" + shown(x, "") + "`" for x in names[:4])  # noqa: E731
    return "".join("\n\n" + MET[language].format(n, listed(names)) for n, names in found.items())


def propose(t: tr.Tracker, b: tr.Tracker, kept: dict, folder: Path, root: Path, guards, meta: dict) -> str:
    """`root` is a clean checkout of the base, with the token. The only thing that comes from the agent is a patch and three strings."""
    n = kept["n"]
    answer = guard.answer_of(folder / "fix.json", {
        "title": lambda x: isinstance(x, str) and 0 < len(x.strip()) <= 100 and x.isprintable(), "text": guard.words_ok,
        "tests": lambda x: isinstance(x, list) and all(isinstance(y, str) and len(y) < 300 for y in x), "run": guard.maybe(guard.words_ok),
        "shows": guard.maybe(guard.words_ok), "stop": guard.maybe(guard.words_ok)})
    title, text = (guard.clean(answer[k], t.code) for k in ("title", "text"))
    title, text = (CLOSES.sub(ISSUE, x) for x in (title, text))   # only the line below closes something
    patch = folder / "fix.patch"
    ask = lambda why: ask_user(b, n, why, text, meta)  # noqa: E731
    if answer["stop"] or not patch.is_file() or not patch.read_bytes().strip():
        return ask([guard.clean(answer["stop"], t.code) if answer["stop"] else "no change was written"])
    if odd := laid(root, patch, kept["base"]):
        return ask([odd])
    files = changed(root)
    why = danger(files) + [f"it touches the rules that judge a pull request: {f['filename']}" for f in files if guards(f["filename"])]
    if odd := [f["filename"] for f in files if not ORDINARY.search(f["filename"])]:
        why.append(f"it touches files that are not code, text or tests: {', '.join(odd[:4])}")
    if why:   # not even a branch: services outside GitHub Actions may build one by themselves
        git(root, "reset", "--hard", "-q", "HEAD")
        return ask(why)
    api = t.api or tr.gh_api
    beside = met_text(met(api, t.code, files, kept["branch"]), "it" if guard.lang(meta) is guard.WORDS["it"] else "en")
    git(root, "-c", "user.name=bug-fix", "-c", "user.email=bug-fix@users.noreply.github.com", "commit", "-q", "-m", title)
    git(root, "push", "origin", f"HEAD:refs/heads/{kept['branch']}")
    proof = "" if not (answer["tests"] and answer["run"]) else "\n\n" + "\n".join(
        f"- `{CLOSES.sub(ISSUE, shown(x, t.code))[:300]}`" for x in [*answer["tests"][:5], answer["run"], *filter(None, [answer["shows"]])])
    new = {
        "title": title, "head": kept["branch"], "base": kept["base"], "body": f"{text}{proof}{beside}\n\n{NOT_RUN['it' if guard.lang(meta) is guard.WORDS['it'] else 'en']}\n\nCloses {tr.ref(n)}"}
    # where the door merges, a draft is what it does not take: nobody has proved or read this one yet
    pr = api("POST", f"repos/{t.code}/pulls", {**new, "draft": True} if door_on(root) else new)
    return f"{tr.ref(n)}: pull request {pr['number']}, not proved and not read yet"


def door_on(root: Path) -> bool:
    """As the base has it: `root` is its clean checkout. Unreadable counts as on."""
    path = root / ".github" / "door.json"
    try:
        return path.is_file() and json.loads(path.read_text("utf-8")).get("mode") == "on"
    except (OSError, ValueError, AttributeError):
        return True


def shown(text: str, repo: str) -> str:
    try:
        return guard.clean(re.sub(r"[\x00-\x1f\x7f`]+", " ", text), repo)[:500]
    except Refused:
        return "the reason holds a text that cannot be shown here"


def ask_user(b: tr.Tracker, n, why: list, text: str, meta: dict) -> str:
    """To the user's lane, with what the change would have done. Nothing was published."""
    mine, i = b.own_comment(n, kind="severity"), b.issue(n)
    if not mine:
        raise Refused(f"{tr.ref(n)} was never triaged")
    italian = guard.lang(meta) is guard.WORDS["it"]
    question = ("La correzione preparata non è stata pubblicata. Va fatta così?" if italian else
                "The fix that was prepared has not been published. Should it be done this way?")
    # the names in it were chosen by the agent
    reasons = "\n".join(f"- `{shown(x, b.code)}`" for x in why)
    b.say(n, {**mine[1], "decide": question}, f"{mine[0]['body'].split(chr(10), 1)[1]}\n\n{text}\n\n**?** {question}\n\n{reasons}")
    b.add(n, [b.ensure(tr.CONFIRM, "d93f0b")])
    b.drop(n, i, [tr.DOING, tr.PAUSED] + [b.priority_label(p) for p in tr.PRIORITY.values()])
    return f"{tr.ref(n)} waits for the user: " + "; ".join(shown(x, b.code) for x in why)
