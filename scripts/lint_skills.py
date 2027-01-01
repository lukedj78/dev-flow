#!/usr/bin/env python3
r"""lint_skills.py — sanity-check every skill in the repo

Checks:
  1. Every */SKILL.md has valid YAML frontmatter with `name` + `description`.
  2. The `name:` field matches the directory name.
  3. The `description:` field has both "Triggers" and "Not for:" markers (style guide).
  3b. The `description:` fits in 1024 characters — the Agent Skills spec cap.
  4. No SKILL.md or references/*.md cites the absolute path `~/my-skills/`
     (portability — skills must work from any install dir).
  5. Phase values cited in skill text use snake_case (no `module-added` etc.).
  6. All cross-references to sibling skills (`<name>/SKILL.md` style) point at
     a sibling that actually exists.
  7. Every skill listed in install.sh / uninstall.sh exists on disk.
  8. Capabilities named in body headings / `shadcn add` commands are also named
     in the description — skills are selected on the description, so a capability
     it never mentions is unreachable.
  9. Bare-backtick skill names at a routing marker ("invoke", "route to",
     "hands off to", "that's") point at a skill that exists - check 6 only
     catches the <name>/SKILL.md form, so a dangling name in prose used to
     survive.
  10. Every skill in the taxonomy is mentioned in the README catalogue, in
     either form it uses (a `### \`name\`` prose section or a `| \`name\` |`
     table row). Adding a skill and forgetting the README is silent otherwise.
  11. Skill counts stated in prose (README, CONTEXT, the map, the installers)
     match reality — total and per family.

(The published site — `docs/index.html` + `docs/skills/` — is generated separately:
run `python3 scripts/build_site.py --check`.)

Exit codes:
  0 = clean (notes are informational and never change the exit code)
  1 = warnings only
  2 = errors (broken frontmatter, missing files, etc.)

Run from the repo root.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:   # main() refuses to lint without it; the module stays importable for tests that need no YAML
    yaml = None


ERRORS: list[str] = []
WARNINGS: list[str] = []
NOTES: list[str] = []
SKILL_NAMES: set[str] = set()

# --- check 3b: description length ------------------------------------------
#
# The Agent Skills spec (https://agentskills.io/specification) caps
# `description` at 1024 characters, and Agent Plugins v1.0.0 §7.1 requires a
# client to SKIP a skill that does not conform. Over the cap, the skill is not
# "a bit long" — it silently does not exist for the agent.
#
# This collides with our own style guide, which asks every description to carry
# its triggers and a "Not for:" clause: that is what pushed 14 of the 42 over.
# All 14 have since been cut back, and not one trigger phrase was lost — the
# length was explanation duplicated from the body, not triggers. So the escape
# hatch below is EMPTY, and shortening is the only remedy.
#
# GRANDFATHERED may only SHRINK, never grow. A skill not on the list going over
# the cap is an error, and an entry that no longer needs the exemption is an
# error too — so the list cannot go stale.
DESC_MAX = 1024
DESC_WARN = 900

GRANDFATHERED_LONG_DESC: set[str] = set()


def err(msg: str) -> None:
    ERRORS.append(msg)


def warn(msg: str) -> None:
    WARNINGS.append(msg)


def note(msg: str) -> None:
    """Informational only — reported, but never changes the exit code."""
    NOTES.append(msg)


def collect_skill_names(root: Path) -> set[str]:
    return {p.parent.name for p in root.glob("*/SKILL.md")}


def check_frontmatter(skill_md: Path) -> None:
    name = skill_md.parent.name
    text = skill_md.read_text()
    parts = text.split("---", 2)
    if len(parts) < 3:
        err(f"{skill_md}: no YAML frontmatter (missing --- delimiters)")
        return
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError as e:
        err(f"{skill_md}: frontmatter is not valid YAML: {e}")
        return
    if not isinstance(fm, dict):
        err(f"{skill_md}: frontmatter is not a mapping")
        return
    if "name" not in fm:
        err(f"{skill_md}: frontmatter missing required `name:` field")
    elif fm["name"] != name:
        err(f"{skill_md}: frontmatter name={fm['name']!r} != directory {name!r}")
    if "description" not in fm:
        err(f"{skill_md}: frontmatter missing required `description:` field")
        return
    desc = fm["description"]
    if not desc:
        err(f"{skill_md}: empty description")
        return
    desc_len = len(desc)
    if desc_len > DESC_MAX:
        if name in GRANDFATHERED_LONG_DESC:
            note(
                f"{skill_md}: description is {desc_len} chars, over the {DESC_MAX} cap "
                f"(grandfathered — a spec-conforming client skips this skill entirely)"
            )
        else:
            err(
                f"{skill_md}: description is {desc_len} chars, over the {DESC_MAX} cap of "
                f"the Agent Skills spec — a conforming client will skip this skill. Shorten it "
                f"(do not add it to GRANDFATHERED_LONG_DESC: that list only shrinks)"
            )
    elif name in GRANDFATHERED_LONG_DESC:
        err(
            f"{skill_md}: description now fits in {desc_len}/{DESC_MAX} chars — drop "
            f"'{name}' from GRANDFATHERED_LONG_DESC in scripts/lint_skills.py"
        )
    elif desc_len > DESC_WARN:
        note(
            f"{skill_md}: description is {desc_len} chars, close to the {DESC_MAX} cap "
            f"(over it, a conforming client skips the skill)"
        )
    desc_lower = desc.lower()
    has_invocation_marker = any(m in desc_lower for m in (
        "trigger", "use when", "use whenever", "use to ", "use this", "use for ",
    ))
    if not has_invocation_marker:
        warn(f"{skill_md}: description has no 'Triggers on:' / 'Use when' / 'Use to' marker (style guide)")
    if "not for" not in desc_lower:
        warn(f"{skill_md}: description has no 'Not for:' clause (style guide)")


def check_no_absolute_paths(path: Path) -> None:
    text = path.read_text(errors="ignore")
    if "~/my-skills/" in text:
        err(f"{path}: contains hardcoded `~/my-skills/` (skills must be path-portable)")


KEBAB_PHASE_RE = re.compile(r"\bmodule-added\b")


def check_phase_normalization(path: Path) -> None:
    # contracts.md (the canonical schema) and the operative SKILL.md "Updating
    # meta.json" section both intentionally cite "module-added" to document
    # it as a legacy alias accepted by update_meta.py. Skip the check there.
    if path.name == "contracts.md":
        return
    text = path.read_text(errors="ignore")
    # If the only occurrences are inside backticks of the alias normalization
    # block (which mentions both spellings together), skip — that's documentation,
    # not actual usage.
    alias_doc_re = re.compile(r"`module-added`\s*(?:→|->|to)\s*`module_added`")
    text_without_alias_doc = alias_doc_re.sub("", text)
    if KEBAB_PHASE_RE.search(text_without_alias_doc):
        warn(f"{path}: cites legacy kebab `module-added` (use `module_added`)")


# --- check 8: capabilities must be reachable from the description ---------
#
# Skills are selected on the frontmatter `description:`, never on the body. A
# capability documented in a section whose name never appears in the description
# is unreachable — the skill will not load for the request that needs it, and we
# will hand-roll the thing the section exists to prevent. (This is not
# hypothetical: `<Questionnaire />` shipped that way.)
#
# Signal: an artifact NAMED IN A HEADING, or installed by an explicit `add`
# command, is the author declaring "this skill delivers this thing" — so a user
# will one day ask for it by that name.
#
# Distinguishing a user-invocable capability from an internal artifact is not
# mechanically decidable, so internals are listed explicitly below rather than
# guessed at — same principle as TAXONOMY in build_skills_registry.py.
#
# DELIBERATELY NARROW — do not "improve" this by widening it. Both obvious
# extensions were prototyped against the corpus and measured; both are
# net-negative:
#
#   references/*.md headings  → 185 findings across 37 skills. ~150 of them are
#       one cause: `references/contracts.md` is vendored into 30 skills
#       byte-identically, and its headings (`artifacts`, `tracker`/`scrum`,
#       `phase`, `stack`) document the CONTRACT SCHEMA, not capabilities. The
#       rest are structural or prose headings (`await`, `https`, `h-screen`).
#       Reference headings organise a document; SKILL.md headings declare what
#       the skill does. Only the second is a reachability signal.
#
#   npm/pnpm/yarn/bun install → 8 findings, almost all dependencies rather than
#       capabilities (`next@latest`, `typescript@`, `next-themes`) plus flags
#       leaking through the regex. `shadcn add <item>` is different in kind: its
#       argument is always a NAMED USER-FACING COMPONENT, which is exactly the
#       thing someone asks for by name.
#
# Scope is the whole value here. A check that fires 185 times is a check nobody
# reads — see the shadscan skill on advisory fatigue for the same lesson.
INTERNAL_ARTIFACTS: dict[str, set[str]] = {
    # <skill>: {tokens that are implementation details, not things a user asks for}
    "forms": {"formactions"},  # internal toolkit component, never requested by name
}

HEADING_RE = re.compile(r"^#{2,3}\s+(.+)$", re.M)
BACKTICKED_RE = re.compile(r"`([^`]+)`")
ADD_CMD_RE = re.compile(r"shadcn(?:@latest)?\s+add\s+([@\w/-]+)")
JSX_RE = re.compile(r"^<\s*(\w+)\s*/?>$")
IDENT_RE = re.compile(r"^[A-Za-z][\w-]{2,}$")


def _capability_tokens(text: str) -> set[str]:
    """Artifacts this skill declares it delivers, as lowercase tokens."""
    tokens: set[str] = set()
    for heading in HEADING_RE.findall(text):
        for raw in BACKTICKED_RE.findall(heading):
            raw = raw.strip()
            jsx = JSX_RE.match(raw)
            if jsx:
                tokens.add(jsx.group(1).lower())
            elif IDENT_RE.match(raw) and "." not in raw:
                tokens.add(raw.lower())
    for item in ADD_CMD_RE.findall(text):
        if item.startswith("-"):  # a flag, not an item
            continue
        # `@ns/item` is reachable if the description names either half
        tokens.add(item.lstrip("@").replace("/", " ").strip().lower())
    return tokens


def check_capability_reachable(skill_md: Path) -> None:
    name = skill_md.parent.name
    text = skill_md.read_text()
    parts = text.split("---", 2)
    if len(parts) < 3:
        return  # frontmatter check already reported it
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return
    if not isinstance(fm, dict) or not fm.get("description"):
        return
    desc = fm["description"].lower()
    allowed = INTERNAL_ARTIFACTS.get(name, set())

    for token in sorted(_capability_tokens(text)):
        if token in allowed:
            continue
        # a multi-word token (from `@ns/item`) is reachable if any part is named
        if any(part in desc for part in token.split()):
            continue
        warn(
            f"{skill_md}: body documents `{token}` but the description never names it — "
            f"the skill will not load for a request that asks for it by name "
            f"(add the trigger word, or list it in INTERNAL_ARTIFACTS)"
        )


SKILL_REF_RE = re.compile(r"`([a-z][a-z0-9-]+)/(SKILL\.md|references/[a-z0-9-]+\.md)`")


def check_skill_references(path: Path, all_skills: set[str]) -> None:
    text = path.read_text(errors="ignore")
    for m in SKILL_REF_RE.finditer(text):
        skill_name = m.group(1)
        if skill_name not in all_skills:
            # Not a sibling skill ref (could be a path inside the project)
            continue
        rel_path = Path(skill_name) / m.group(2)
        if not rel_path.exists():
            err(f"{path}: references {m.group(0)} but {rel_path} does not exist")


# Routing markers: prose that hands work to another skill. A kebab-case token
# in backticks right after one of these is a sibling skill, not a package —
# which is how `setup-deploy` stayed routed-to for months without existing
# (check_skill_references only sees `<name>/SKILL.md` paths).
#
# Deliberately narrow. A bare "→ `x`" is NOT a marker: this repo uses arrows
# for token → Tailwind-class mappings ("accent → `bg-accent`"), and a bare
# "use `x`" is almost always an npm package. Both produced only false
# positives. Verbs that name a hand-off do not.
ROUTING_REF_RE = re.compile(
    r"(?:invoke|invokes|invoked|"
    r"route to|routes to|routed to|routing to|"
    r"hand(?:s|ed)? off to|delegate to|delegates to|defer to|defers to|"
    r"that's|that is)\s+`([a-z][a-z0-9]*(?:-[a-z0-9]+)+)`",
    re.IGNORECASE,
)

# Kebab-case names that appear at a routing marker but are NOT our skills —
# external CLIs or packages. Add a line here when a legitimate external name
# trips the check.
ROUTING_REF_ALLOWLIST: frozenset[str] = frozenset({
    "vercel-doctor",       # a skill AND the upstream CLI it wraps; cited both ways
    "expo-auth-session",   # npm package — the OAuth client half on mobile
})


def check_routing_references(path: Path, all_skills: set[str]) -> None:
    """Check #9 — bare-backtick skill names at a routing marker must exist."""
    text = path.read_text(errors="ignore")
    for m in ROUTING_REF_RE.finditer(text):
        name = m.group(1)
        if name in all_skills or name in ROUTING_REF_ALLOWLIST:
            continue
        err(
            f"{path}: routes to `{name}` but no such skill exists "
            f"(add it to ROUTING_REF_ALLOWLIST in lint_skills.py if it is an "
            f"external package or CLI)"
        )


# --- check 10: the README catalogue covers every skill ----------------------
#
# The catalogue is 400+ lines of HAND-WRITTEN prose — Input / Output / how it
# works — plus compact table rows for the families where a section each would
# be 160 lines of scroll. That prose is an asset; generating it from
# skills.json would trade it for a thinner table. So this does NOT generate
# anything. It checks the one thing that silently rots: a skill gets added and
# nobody adds it to the README. (`coss-ui` had been missing for months.)
#
# Both documentation depths count. The reverse direction is deliberately NOT
# checked: those tables also list `module-add` module names (auth, db, ci, …)
# which are not skills, so "extra" rows are normal and flagging them would be
# noise.
CATALOGUE_END = "## How the skills compose"
PROSE_RE = re.compile(r"^### `([a-z][a-z0-9-]+)`", re.M)
ROW_RE = re.compile(r"^\| `([a-z][a-z0-9-]+)`", re.M)


def check_readme_catalogue(readme: Path, all_skills: set[str]) -> None:
    if not readme.exists():
        warn(f"{readme}: not found (skipping catalogue check)")
        return
    text = readme.read_text()
    # The heading carries the count, so match on the stable half.
    # The heading deliberately carries no count: it is also the anchor target
    # (#the-skills-in-detail), and a number in an anchor breaks every inbound
    # link the day the count changes — which is exactly what happened at 44.
    m = re.search(r"^## The skills, in detail$", text, re.M)
    if not m:
        warn(f"{readme}: no '## The skills, in detail' heading (skipping catalogue check)")
        return
    try:
        section = text[m.start():text.index(CATALOGUE_END, m.start())]
    except ValueError:
        warn(f"{readme}: catalogue has no '{CATALOGUE_END}' terminator (skipping)")
        return
    documented = set(PROSE_RE.findall(section)) | set(ROW_RE.findall(section))
    for skill in sorted(all_skills - documented):
        err(
            f"{readme}: `{skill}` exists but the catalogue never mentions it — "
            f"add a `### `{skill}`` section or a table row to its family"
        )


# --- check 11: stated counts must match reality ----------------------------
#
# The count is written out in ~20 places across five files, and it went stale
# three times in one week — each time only partly, because a grep for "43
# skills" misses "There are 43.", "packaging of all 43" and "Install all 43
# dev-flow skills (5 core + ...)". The family breakdown rots on its own too:
# adding `spec-review` moved the total to 44 everywhere and left "5 core" in
# both installers.
#
# Totals are matched by an EXPLICIT list of phrasings rather than a generic
# `(\d+) skills` regex. That regex was tried and is unusable: family counts use
# the same wording ("the 15 web-stack skills"), and CONTEXT.md's "33 skills"
# is the vendored-contract copy count, not a skill count. Adding a new phrasing
# here is a one-line change; drowning the check in false positives is not
# recoverable.
#
# One quirk to know when writing ABOUT this check: it scans prose, so prose
# that quotes a stale count as an example trips it — the README described
# check 11 by reproducing two of the phrasings it had caught, and the check
# dutifully flagged them. Describe such examples rather than reproducing them
# verbatim. The alternative (teaching the check to recognise an example) makes
# it cleverer and less trustworthy, which is the wrong trade for a guard.
FAMILIES = "core|web|agent|mobile|monorepo|refactor"
# The list started as the five files a release touches, and that was the bug:
# `dev-flow/SKILL.md` and its external-skills reference both open by stating the
# suite size, and both sat at 45 while the check reported clean. A count in prose
# is in scope wherever it lives — add the file here when you write one.
COUNT_FILES = ["README.md", "CONTEXT.md", "docs/dev-flow-skill-map.html",
               "install.sh", "uninstall.sh", "dev-flow/SKILL.md",
               "dev-flow/references/external-skills.md",
               "docs/skill-doctor-referto.html",
               # What a marketplace user reads first. All three said "43" while the suite had 52.
               ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
               "dist/agent-plugin/plugin.json"]
TOTAL_PATTERNS = [
    r"\b(\d+) skills \(", r"containing (\d+) skills", r"[Ss]hould print (\d+)",
    r"all (\d+) skills", r"map of the (\d+) skills", r"my-skills — (\d+) skills",
    r'class="g">(\d+) skills', r"The (\d+) skills, in detail", r"All (\d+), by function",
    r"registry of all (\d+) skills", r"across all (\d+) skills", r"There are (\d+)\.",
    r"(\d+) skill folders", r"Install all (\d+) dev-flow skills",
    r"Remove all (\d+) dev-flow skills", r"suite is (\d+) skills",
    r"packaging of all (\d+)", r"one of our (\d+) skills", r"exercising all (\d+) skills",
    # Found by eye, not by the check: the plugin blurb and the docs link sat at 44
    # in README + the skill map for two releases. These are safe to match because
    # no family count is ever phrased "All N skills arrive" or "Browse the N skills".
    r"All (\d+) skills arrive", r"All (\d+) arrive namespaced", r"Browse the (\d+) skills",
    r"ships (\d+) skills", r"(\d+) skill nel repo",
    # The skill-map's metric card is a bare number with no adjacent word, so no
    # prose pattern above could ever match it. It sat at 44 for a full release.
    r'>skills</div><div class="v"[^>]*>(\d+)<',
    # The plugin manifests' blurbs (generated from build_plugin_manifest.py) and the marketplace entry.
    # "over one .workflow" anchors it: external-skills.md quotes a third-party suite as "25 skills over …".
    r"and (\d+) skills that", r"(\d+) skills over one \.workflow",
]
# A family name followed by a dash introduces a list, not a count ("2 agent — eve").
# And a version number in front of one is not a count either: "Next.js 16 web" is a
# heading about Next.js 16, not a claim that there are 16 web skills. That false
# positive showed up the first time a skill was added after this check existed.
FAMILY_COUNT_RE = re.compile(
    rf"(?<!next\.js )(?<!next )\b(\d+)\s+({FAMILIES})\b(?!\s*[-–—]\s*)", re.I
)
# The README's diagram puts the count after the name: "WEB FAMILY (15 skills)". It said 15 when there were 18.
FAMILY_PAREN_RE = re.compile(rf"\b({FAMILIES}) FAMILY \((\d+) skills\)", re.I)


def check_stated_counts(root: Path, all_skills: set[str]) -> None:
    try:
        registry = json.loads((root / "skills.json").read_text())
    except Exception:
        warn("skills.json unreadable — skipping the stated-count check")
        return
    total = len(all_skills)
    per_family: dict[str, int] = {}
    for entry in registry.get("skills", []):
        per_family[entry["family"]] = per_family.get(entry["family"], 0) + 1

    for rel in COUNT_FILES:
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(errors="ignore")
        for pattern in TOTAL_PATTERNS:
            for m in re.finditer(pattern, text):
                if int(m.group(1)) != total:
                    err(f"{path}: \"{m.group(0).strip()}\" — there are {total} skills")
        for m in FAMILY_COUNT_RE.finditer(text):
            fam = m.group(2).lower()
            if fam in per_family and int(m.group(1)) != per_family[fam]:
                err(f"{path}: \"{m.group(0)}\" — there are {per_family[fam]} {fam} skills")
        for m in FAMILY_PAREN_RE.finditer(text):
            fam = m.group(1).lower()
            if fam in per_family and int(m.group(2)) != per_family[fam]:
                err(f"{path}: \"{m.group(0)}\" — there are {per_family[fam]} {fam} skills")
        if rel.endswith(".json") and "{count}" in text:
            err(f"{path}: an unfilled {{count}} placeholder — build it with scripts/build_plugin_manifest.py")


def check_installer_skills(installer_path: Path, all_skills: set[str]) -> None:
    if not installer_path.exists():
        warn(f"{installer_path}: not found (skipping installer check)")
        return
    text = installer_path.read_text()
    # Extract entries from SKILLS=(...) block, tolerating bash comments
    m = re.search(r"SKILLS=\((.*?)\n\)", text, re.DOTALL)
    if not m:
        warn(f"{installer_path}: no SKILLS=(...) block found")
        return
    block = m.group(1)
    # Strip bash comments
    block_clean = re.sub(r"#.*$", "", block, flags=re.MULTILINE)
    listed = re.findall(r"^\s*([a-z][a-z0-9-]+)\s*$", block_clean, re.MULTILINE)
    listed_set = set(listed)
    missing_on_disk = listed_set - all_skills
    missing_in_installer = all_skills - listed_set
    for s in missing_on_disk:
        err(f"{installer_path}: lists `{s}` but it does not exist on disk")
    for s in missing_in_installer:
        warn(f"{installer_path}: misses `{s}` (exists on disk but not in installer)")


# ---------------------------------------------------------------------------
# Check 12 — installed vs repo.
#
# The repo is the source of truth, but the agent loads ~/.claude/skills. Those
# two drift the moment you edit here and forget `./install.sh`, and nothing
# else notices: the linter passes (the repo is fine), the skill fires (a copy
# exists), and it is simply the wrong text. One real run found 25 of 43
# installed skills stale — every one of them corrected earlier that same day.
#
# NOTES, never errors: a CI runner has no skills directory, and a divergence
# is a fact about this machine, not a defect in the commit. Warnings would
# fail the build (main() exits 1 on any), which is why this is not one.
# ---------------------------------------------------------------------------
# How many checks this linter runs. Stated in three places outside this file; the
# session that added checks 13 and 14 found nine stale numbers in the skill map alone,
# so
# every count that nothing writes gets a guard the moment it is written down.
CHECK_COUNT = 21
CHECK_COUNT_PATTERNS = [
    r"— (\d+) checks",
    r"Sanity-check every skill — (\d+) checks",
    r'>lint · checks</div><div class="v"[^>]*>(\d+)<',
    # The skill map also states it inside a fake terminal line, where the em-dash
    # belongs to "~/my-skills — 46 skills" and never reaches the number. It sat at
    # 11 next to a metric card reading 15, on the same screen.
    r"(\d+) checks clean",
]


# --- check 18: a path is resolved from the skill that contains it -----------
#
# `references/eve-conventions.md` written inside dev-flow means dev-flow's copy,
# and dev-flow has none — the file belongs to eve-agent. Six of these had built up.
# They read fine because the prose named the owning skill a few words earlier, and
# they break the moment anyone follows the path instead of the sentence.
#
# The rule: a bare `references/x` or `scripts/x` resolves against the skill it is
# written in. Pointing at another skill's file means writing that skill's name.
# The name must carry an EXTENSION. Without that, this matched `scripts/guard` — a directory in the
# projects these skills generate, not a file in the skill — and reported a correct sentence as a
# broken reference, which blocked five commits behind `--no-verify`. Measured before narrowing it:
# every real file under any skill's `references/` or `scripts/` has an extension, and exactly one
# extensionless backticked path exists in the whole suite (that sentence). So this loses nothing.
SKILL_REL_RE = re.compile(r"`((?:references|scripts)/[A-Za-z0-9._-]*\.[A-Za-z0-9]+)`")


def check_local_paths_resolve(root: Path, all_skills: set[str]) -> None:
    owner: dict[str, list[str]] = {}
    for skill in all_skills:
        for sub in ("references", "scripts"):
            d = root / skill / sub
            if d.is_dir():
                for f in d.iterdir():
                    owner.setdefault(f"{sub}/{f.name}", []).append(skill)

    scanned = 0
    for skill in sorted(all_skills):
        docs = [root / skill / "SKILL.md", *sorted((root / skill / "references").glob("*.md"))]
        for md in docs:
            if not md.exists():
                continue
            scanned += 1
            for m in SKILL_REL_RE.finditer(md.read_text(errors="ignore")):
                rel = m.group(1)
                if (root / skill / rel).exists():
                    continue
                elsewhere = [o for o in owner.get(rel, []) if o != skill]
                if elsewhere:
                    err(
                        f"{md}: `{rel}` resolves inside `{skill}`, which has no such file — "
                        f"it belongs to `{elsewhere[0]}`. Write `{elsewhere[0]}/{rel}`."
                    )
                else:
                    err(f"{md}: `{rel}` points at a file that does not exist in `{skill}`")
    if not scanned:
        warn("check 18 scanned no skill documents — the glob is wrong, not the repo")


# --- check 17: the agent-guards suite size, where prose states it ----------
#
# Three files said "28 tests" while `npm test` printed 29. Nothing connected the
# number to the suite, so it went stale the commit a test was added and stayed
# stale across releases. Read it from the runner's own plan line instead.
GUARDS_TEST_COUNT_RE = re.compile(r"(\d+) tests\b")


def check_guards_test_count(root: Path) -> None:
    src = root / "agent-guards" / "test"
    if not src.exists():
        return
    real = 0
    # The suite is compiled JS, not TS — an *.ts glob here found nothing, the check
    # warned instead of failing, and a wrong count sailed through. Match both.
    for f in [*src.rglob("*.js"), *src.rglob("*.ts")]:
        real += len(re.findall(r"^\s*test\(", f.read_text(errors="ignore"), re.M))
    if not real:
        warn("agent-guards: no `test(` calls found — check 17 skipped")
        return
    for rel in ("README.md", "agent-guards/README.md", "eve-agent/references/eve-patterns.md"):
        path = root / rel
        if not path.exists():
            continue
        for m in re.finditer(r"(?:CI runs (?:the )?\*{0,2})(\d+)\*{0,2} tests", path.read_text(errors="ignore")):
            if int(m.group(1)) != real:
                err(f"{path}: \"{m.group(0)}\" — the guards suite has {real}")


# --- check 19: the eve recipe count, derived from the recipes ---------------
#
# The README said "Ten composed recipes" while eve-patterns.md had twelve. It had
# been wrong since §11 was written and nobody noticed, because no check derived
# it — the same failure mode as the skill count and the guards suite, in a file
# that gets read far more often than it gets counted.
WORDS = {
    1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
    8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen",
    14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen",
    19: "nineteen", 20: "twenty",
}


NUMBER_WORD_RE = re.compile(
    r"\b(" + "|".join(WORDS.values()) + r"|\d+) composed recipes", re.I
)


def check_eve_recipe_count(root: Path) -> None:
    """`N composed recipes` must match the numbered sections in eve-patterns.md."""
    patterns = root / "eve-agent" / "references" / "eve-patterns.md"
    if not patterns.exists():
        return
    real = len(re.findall(r"^## \d+\.", patterns.read_text(errors="ignore"), re.M))
    if not real:
        warn("eve-patterns.md: no numbered recipes found — check 19 skipped")
        return
    word = WORDS.get(real, str(real))
    for rel in ("README.md", "CONTEXT.md", "eve-agent/SKILL.md", SKILL_MAP):
        path = root / rel
        if not path.exists():
            continue
        # Only a number word or a digit counts. `[A-Za-z]+` also matched the `s`
        # of "eve's composed recipes", because \b sits between the apostrophe and
        # the letter — a guard whose first run is a false positive gets disabled.
        for m in re.finditer(NUMBER_WORD_RE, path.read_text(errors="ignore")):
            if m.group(1).lower() not in {word, str(real)}:
                err(f"{path}: \"{m.group(0)}\" — eve-patterns.md has {real}")


# --- check 20: two skills that share a trigger phrase must exclude each other ------
#
# The agent picks a skill from its description alone. "add auth" sat in both module-add's and
# rn-module-add's triggers, "artboard" in iframe-canvas's and wireframe-canvas's, and neither of
# each pair named the other in its `Not for:` — so the description gave the agent nothing to choose
# by (AUDIT.md §6.6). A phrase that is a contract value (a phase, a framework) is not a trigger.
TRIGGER_PHRASE_RE = re.compile(r'["“]([^"”]{4,80})["”]')
NOT_TRIGGERS = {"next", "expo-rn", "monorepo", "agent", "use client"}


def check_shared_triggers(root: Path, all_skills: set[str]) -> None:
    sys.path.insert(0, str(root / "dev-flow" / "scripts"))
    try:
        import phases
        contract_values = NOT_TRIGGERS | set(phases.PHASES)
    except ImportError:
        contract_values = set(NOT_TRIGGERS)
    descriptions: dict[str, str] = {}
    for name in sorted(all_skills):
        text = (root / name / "SKILL.md").read_text(errors="ignore")
        try:
            fm = yaml.safe_load(text.split("---")[1]) or {}
        except Exception:
            continue  # check 1 reports a broken frontmatter
        descriptions[name] = str(fm.get("description") or "")
    owners: dict[str, set[str]] = {}
    for name, desc in descriptions.items():
        for phrase in TRIGGER_PHRASE_RE.findall(desc):
            phrase = phrase.strip().lower()
            if phrase not in contract_values:
                owners.setdefault(phrase, set()).add(name)
    for phrase, names in sorted(owners.items()):
        for a in sorted(names):
            not_for = descriptions[a].split("Not for", 1)[1] if "Not for" in descriptions[a] else ""
            for b in sorted(names - {a}):
                if b not in not_for:
                    err(f"{a}/SKILL.md: shares the trigger \"{phrase}\" with `{b}`, but its `Not for:` "
                        f"does not name `{b}` — the agent chooses on the description alone")


# --- check 21: dated facts older than STALE_DAYS are named, never failed -------------
#
# Third-party facts age: versions, security floors, flags. resources.md's rule is "anything older than
# a couple of months is a row to re-read", and nothing applied it — contracts.md kept calling Next 16.3
# `latest` after 16.4.0 shipped (AUDIT.md §6.10). A note per file, with its oldest marker; notes never
# change the exit code, because a fact being old is a reason to re-read it, not proof it is wrong.
STALE_DAYS = 60
DATED_MARKER_RE = re.compile(
    r"\b(verified|re-verified|checked|snapshot date|last pass|read|re-swept|re-measured|re-counted|as of)\b:?\s*(?:on\s+)?"
    r"(20\d\d-\d\d(?:-\d\d)?)\b", re.I)
# Dated records of what happened, not facts that can go stale.
# Files whose dates are the RECORD, not a claim needing refresh. A changelog row, a dated spec and a
# watch-pass row all say "this was true on that date" on purpose; re-dating them would falsify the
# history the file exists to keep. `vercel-changelog-watch.md` joined on 2026-11-05, when a date sweep
# found its 2026-07-30 log rows flagged — rows that must never move.
STALE_EXEMPT = ("CHANGELOG.md", "AUDIT.md", "docs/superpowers/", "evals/compliance/baselines/", "dist/",
                "docs/vercel-changelog-watch.md")


def check_stale_markers(root: Path, today=None) -> None:
    import datetime
    today = today or datetime.date.today()
    tracked = subprocess_lines(root, ["git", "ls-files", "*.md"])
    for rel in tracked:
        if rel.startswith(STALE_EXEMPT) or (rel.endswith("/references/contracts.md")
                                              and rel != "dev-flow/references/contracts.md"):
            continue
        text = (root / rel).read_text(errors="ignore")
        # A line's freshness is its NEWEST marker, not its oldest. "checked X, re-checked Y" is how a
        # re-verification records what it replaced; flagging the X half made that unwritable, so the only
        # way to quiet the note was to delete the history it was asking for. Per line, not per file:
        # one fresh date must not vouch for every other claim in the document.
        newest: dict[int, tuple[datetime.date, str]] = {}
        for m in DATED_MARKER_RE.finditer(text):
            stamp = m.group(2)
            try:
                day = datetime.date.fromisoformat(stamp if len(stamp) == 10 else stamp + "-01")
            except ValueError:
                continue
            line = text.count("\n", 0, m.start()) + 1
            if line not in newest or day > newest[line][0]:
                newest[line] = (day, m.group(0))
        old = [(day, line, marker) for line, (day, marker) in newest.items()
               if (today - day).days > STALE_DAYS]
        if old:
            day, line, marker = min(old)
            more = f" (+{len(old) - 1} more)" if len(old) > 1 else ""
            note(f"{rel}:{line}: \"{marker}\" is {(today - day).days} days old{more} — re-read the fact "
                 f"against its source, then update the date")


def subprocess_lines(root: Path, cmd: list[str]) -> list[str]:
    import subprocess
    try:
        return subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return []


def check_lint_check_count(root: Path) -> None:
    """The number of checks, stated in the README and on the skill map."""
    for rel in ("README.md", "CONTEXT.md", SKILL_MAP):
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(errors="ignore")
        for pattern in CHECK_COUNT_PATTERNS:
            for m in re.finditer(pattern, text):
                if int(m.group(1)) != CHECK_COUNT:
                    err(
                        f"{path}: \"{m.group(0).strip()}\" — the linter runs "
                        f"{CHECK_COUNT} checks"
                    )


VENDORED_SOURCE = [
    ("bug-triage/scripts/triage.py", "bug-fix/scripts/triage.py"),
    ("bug-triage/scripts/trackers.py", "bug-fix/scripts/trackers.py"),
    ("bug-triage/scripts/guard.py", "bug-fix/scripts/guard.py"),
    # (tested source, the copy a skill hands to a project — or runs itself)
    ("agent-guards/src/guards.ts", "eve-agent/references/guards.template.ts"),
    # The lock and atomic write for .workflow/meta.json. Each skill installs standalone and cannot
    # import from dev-flow, so every skill that writes meta.json carries a copy. The lock only works
    # if all writers take the same one, which is why the copies must not drift.
    *(("dev-flow/scripts/meta_io.py", f"{skill}/scripts/meta_io.py")
      for skill in ("app-verification", "design-md-to-app", "forms", "founder-intelligence", "registry-intake",
                    "release-intelligence", "scrum", "spec-review", "wireframe-canvas")),
    # What the user was shown when they chose, beside their words.
    *(("dev-flow/scripts/asked.py", f"{skill}/scripts/asked.py") for skill in ("project-infra-setup", "wireframe-canvas")),
    # How a task line of tasks.md is read. wireframe-canvas had a pattern of its own and lost the Setup tasks (issue 165).
    ("scrum/scripts/task_lines.py", "wireframe-canvas/scripts/task_lines.py"),
    # How a story of the PRD is read. Two patterns, and the one of app-verification lost `**US-1. Title.**`.
    *(("prd-from-idea/scripts/story_lines.py", f"{skill}/scripts/story_lines.py") for skill in ("app-verification", "qa-testing")),
    # What a project is made of (web, mobile, agent, api, cli, other). One answer for every skill: app-security
    # had its own Next/Expo detection and missed Expo configured by app.config.ts (2026-10-18).
    *(("dev-flow/scripts/surfaces.py", f"{skill}/scripts/surfaces.py") for skill in ("app-security", "app-verification", "module-add")),
    # The oldest eve without a published advisory: one number, read by show_state.py and by check_eve_state.py.
    ("dev-flow/scripts/eve_security.py", "eve-agent/scripts/eve_security.py"),
    # The RN version pins. refresh_stack_defaults.py rewrites both tables; the prose around them drifted
    # by hand (rn-bootstrap's still said NativeWind had no v5 when rn-fundamentals had it in preview).
    ("rn-fundamentals/references/stack-defaults.md", "rn-bootstrap/references/stack-defaults.md"),
]

# Vendored by every skill that reads or writes `.workflow/` (CONTEXT.md, "The vendored contract is
# duplication on purpose"). Discovered rather than listed, so a skill that starts carrying it is checked
# from its first commit. Until 2026-10-17 the identity was a manual md5 loop and nothing failed on drift.
VENDORED_EVERYWHERE = [
    ("dev-flow/references/contracts.md", "*/references/contracts.md"),
]


def check_vendored_source(root: Path) -> None:
    """A vendored file must equal the file CI tested.

    `guards.template.ts` is what `eve-agent` writes into `agent/lib/guards.ts`.
    Its tests live in `agent-guards/`, and they test `src/guards.ts`. If the two
    drift, every project gets code that was never tested and the suite stays
    green — the same shape as check 12, one layer out. `meta_io.py` is the same
    case inside the repo: tested in dev-flow, run from five other skills.
    """
    pairs = list(VENDORED_SOURCE)
    for canonical, pattern in VENDORED_EVERYWHERE:
        pairs += [(canonical, str(p.relative_to(root))) for p in sorted(root.glob(pattern))
                  if str(p.relative_to(root)) != canonical]
    for tested, vendored in pairs:
        a, b = root / tested, root / vendored
        if not a.exists() or not b.exists():
            # an error, not a warning: a deleted copy breaks the skill that imports it (final review, 2026-10-18)
            err(f"vendored pair missing: {tested} / {vendored} — copy the canonical file across, or drop the pair")
            continue
        if a.read_bytes() != b.read_bytes():
            err(
                f"{vendored} differs from {tested}, its canonical copy — "
                f"edit the canonical one and copy it across."
            )


SKILL_MAP = "docs/dev-flow-skill-map.html"
MAP_META_RE = re.compile(
    r'<span class="sk[^"]*">([a-z0-9-]+)</span><span class="m">(\d+)·(\d+)r·(\d+)s</span>'
)


def check_skill_map_meta(root: Path) -> None:
    """The skill map states per-skill line/reference/script counts. Nothing writes them.

    Check 11 caught counts that sit next to a word. These sit next to nothing — a bare
    `1122·9r·2s` — so no prose pattern reaches them, and the map is hand-authored so no
    generator refreshes them. On the first run, 9 of the 15 rows were wrong: one skill
    had gained three reference files and one had lost 35 lines, and the map had said
    otherwise through every release since.

    A warning, not a note: unlike check 12 this is a fact about the commit, and CI is
    the right place to stop it.
    """
    path = root / SKILL_MAP
    if not path.exists():
        return
    try:
        registry = json.loads((root / "skills.json").read_text())
    except Exception:
        return  # check_stated_counts already warned about an unreadable registry
    entries = {e["name"]: e for e in registry.get("skills", [])}

    for m in MAP_META_RE.finditer(path.read_text(errors="ignore")):
        name, lines, refs, scripts = m.group(1), *map(int, m.groups()[1:])
        entry = entries.get(name)
        if entry is None:
            warn(f"{path}: skill map lists `{name}`, which is not in skills.json")
            continue
        real = (
            entry["skill_md_lines"],
            len(entry.get("references", [])),
            len(entry.get("scripts", [])),
        )
        if (lines, refs, scripts) != real:
            err(
                f"{path}: `{name}` meta is {lines}·{refs}r·{scripts}s — "
                f"actually {real[0]}·{real[1]}r·{real[2]}s"
            )


def check_installed_in_sync(root: Path, all_skills: set[str]) -> None:
    skills_dir = Path(
        os.environ.get("CLAUDE_SKILLS_DIR", Path.home() / ".claude" / "skills")
    ).expanduser()
    if not skills_dir.is_dir():
        return  # not installed here (CI, or another platform) — nothing to compare

    def files_of(base: Path) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for f in list(base.glob("SKILL.md")) + sorted(base.glob("references/**/*.md")):
            try:
                out[str(f.relative_to(base))] = f.read_bytes()
            except OSError:
                pass
        return out

    stale, missing = [], []
    for name in sorted(all_skills):
        src, dest = root / name, skills_dir / name
        if not (dest / "SKILL.md").exists():
            missing.append(name)
            continue
        if files_of(src) != files_of(dest):
            stale.append(name)

    # A `<name>.bak` left inside the skills dir still carries a SKILL.md that
    # declares the SAME `name:`, so the harness registers both and the stale
    # copy competes for triggering. install.sh stopped creating these on
    # 2026-08-28; older ones linger until removed.
    shadows = sorted(
        d.name for d in skills_dir.glob("*.bak")
        if d.is_dir() and (d / "SKILL.md").exists()
    )

    if stale:
        shown = ", ".join(stale[:8]) + (f" … +{len(stale) - 8}" if len(stale) > 8 else "")
        note(
            f"{len(stale)} installed skill(s) differ from this repo — the agent is loading "
            f"the older text: {shown}. Run ./install.sh"
        )
    if missing:
        shown = ", ".join(missing[:8]) + (f" … +{len(missing) - 8}" if len(missing) > 8 else "")
        note(f"{len(missing)} skill(s) exist here but are not installed: {shown}. Run ./install.sh")
    if shadows:
        shown = ", ".join(shadows[:8]) + (f" … +{len(shadows) - 8}" if len(shadows) > 8 else "")
        note(
            f"{len(shadows)} stale `.bak` folder(s) in {skills_dir} still declare a live "
            f"skill name and will be registered alongside it: {shown}. Remove them"
        )


# --- check 16: the skill map's metric cards -------------------------------
#
# The cards next to "skills" were the last hand-written numbers on the page, and
# two of them had drifted so far that nobody could reconstruct what they counted:
# `web · next 16` read 22 and `how-tos` read 13, against a registry saying 16 web
# skills and 14 knowledge-role ones. Their siblings (`mobile · expo`, `engine ·
# eve`) had always been plain family counts, so the definition was never in doubt
# — only unenforced. Each card is now derived from skills.json or, for `phases`,
# from contract-package's Phase enum. That is one of three copies of the phase
# list, alongside the table in contracts.md and dev-flow/scripts/phases.py; tests
# hold both copies to the table (contract-package's test_core, dev-flow's test_phases).
PHASE_ENUM = "contract-package/src/dev_flow_contract/core.py"
METRIC_RE = re.compile(
    r'<div class="metric"><div class="k">(?:<[^>]+>)*\s*([a-z0-9 ·-]+?)\s*</div>'
    r'<div class="v"[^>]*>(\d+)</div>'
)


def phase_count(root: Path) -> int | None:
    """Members of contract-package's Phase enum, which its tests keep equal to the contract's table."""
    path = root / PHASE_ENUM
    if not path.exists():
        return None
    text = path.read_text(errors="ignore")
    m = re.search(r"^class Phase\b.*?(?=^class |\Z)", text, re.M | re.S)
    return len(re.findall(r'^    [A-Z_]+ = "', m.group(0), re.M)) if m else None


def check_skill_map_metrics(root: Path, all_skills: set[str]) -> None:
    path = root / SKILL_MAP
    if not path.exists():
        return
    try:
        registry = json.loads((root / "skills.json").read_text())["skills"]
    except Exception:
        return  # check_stated_counts already warned
    fam = lambda f: sum(1 for e in registry if e["family"] == f)
    expected = {
        "skills": len(registry),
        "web · next 16": fam("web"),
        "mobile · expo": fam("mobile"),
        "engine · eve": fam("agent"),
        "how-tos": sum(1 for e in registry if e["role"] == "knowledge"),
    }
    phases = phase_count(root)
    if phases:
        expected["phases"] = phases
    else:
        warn(f"{path}: cannot read the Phase enum ({PHASE_ENUM}) — `phases` card unchecked")

    # The by-function list is the other half of the map, and nothing checked it: adding
    # skill 48 bumped a group header to 4 while the group still listed 3 rows, and the
    # metric-card check above was perfectly happy. Membership first, then the cards.
    html = path.read_text(errors="ignore")
    rows = re.findall(r'<span class="sk">([a-z0-9-]+)</span>', html)
    for missing in sorted(all_skills - set(rows)):
        err(f"{path}: `{missing}` is not listed in the by-function section")
    for block in re.split(r'<div class="card grp">', html)[1:]:
        head = re.search(r'<span class="gt">([^<]+)</span><span class="gn">(\d+)</span>', block)
        if not head:
            continue
        actual = len(re.findall(r'<span class="sk">', block))
        if int(head.group(2)) != actual:
            err(f"{path}: group `{head.group(1)}` claims {head.group(2)} skills, lists {actual}")

    seen = set()
    for m in METRIC_RE.finditer(html):
        label, value = m.group(1), int(m.group(2))
        seen.add(label)
        if label in expected and value != expected[label]:
            err(f"{path}: metric card `{label}` says {value} — it is {expected[label]}")
    for label in expected.keys() - seen:
        warn(f"{path}: metric card `{label}` is gone — check 16 no longer covers it")


def main() -> int:
    if yaml is None:
        sys.stderr.write("PyYAML required. Install with: pip install pyyaml\n")
        return 2
    root = Path(".")
    all_skills = collect_skill_names(root)
    if not all_skills:
        sys.stderr.write("No SKILL.md found. Run from repo root.\n")
        return 2

    print(f"→ Linting {len(all_skills)} skills…")

    for skill in sorted(all_skills):
        skill_md = root / skill / "SKILL.md"
        check_frontmatter(skill_md)
        check_no_absolute_paths(skill_md)
        check_phase_normalization(skill_md)
        check_skill_references(skill_md, all_skills)
        check_capability_reachable(skill_md)
        check_routing_references(skill_md, all_skills)

        refs_dir = root / skill / "references"
        if refs_dir.exists():
            for ref in refs_dir.glob("*.md"):
                check_no_absolute_paths(ref)
                check_phase_normalization(ref)
                check_skill_references(ref, all_skills)
                check_routing_references(ref, all_skills)

    check_readme_catalogue(root / "README.md", all_skills)
    check_stated_counts(root, all_skills)
    check_installer_skills(root / "install.sh", all_skills)
    check_installer_skills(root / "uninstall.sh", all_skills)
    check_vendored_source(root)
    check_skill_map_meta(root)
    check_skill_map_metrics(root, all_skills)
    check_guards_test_count(root)
    check_eve_recipe_count(root)
    check_local_paths_resolve(root, all_skills)
    check_lint_check_count(root)
    check_shared_triggers(root, all_skills)
    check_stale_markers(root)
    check_installed_in_sync(root, all_skills)

    print()
    if ERRORS:
        print(f"✗ {len(ERRORS)} error(s):")
        for e in ERRORS:
            print(f"  E {e}")
    if WARNINGS:
        print(f"⚠ {len(WARNINGS)} warning(s):")
        for w in WARNINGS:
            print(f"  W {w}")
    if NOTES:
        print(f"· {len(NOTES)} note(s) — informational, do not fail the build:")
        for n in NOTES:
            print(f"  N {n}")
    if not ERRORS and not WARNINGS:
        print("✓ All clean." if not NOTES else "✓ Clean (notes above).")

    return 2 if ERRORS else (1 if WARNINGS else 0)


if __name__ == "__main__":
    sys.exit(main())
