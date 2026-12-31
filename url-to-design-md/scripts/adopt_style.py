#!/usr/bin/env python3
"""A ready-made style (a Refero Styles DESIGN.md export) -> our DESIGN.md.

The other entrance of this skill measures a page. This one starts from a file somebody else wrote
about a page: prose and tables, no token block, a real brand in every section. The agent decides
what each value becomes; this script refuses the decisions that must not pass quietly.

    adopt_style.py read   <export.md>  --out .workflow/design-source/style
    adopt_style.py build  <adopt.json> --out .workflow/design-source/style
    adopt_style.py accept --out .workflow/design-source/style --workflow .workflow \\
                          --review <review.json> --user-said "<their words>"

`read` turns the export into style.json: what the source says, nothing inferred.
`build` reads adopt.json (the agent's decisions, see references/from-style.md) and stages DESIGN.md,
design-source.md and preview.html. Text contrast is corrected here, on the worst ground.
`accept` moves the staged pair into `.workflow/`, and only with a second agent's review of exactly
that file and the user's own words.

Exit codes: 0 done, 1 refused (the reasons are printed), 2 the input is not a style export,
3 Google Fonts could not be reached. "I could not look" and "it is not there" are different facts.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import analyze
import make_design_md
from make_design_md import px, yaml_scalar

HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
DIM = re.compile(r"-?\d+(?:\.\d+)?(?:px|rem|em)\Z")
FAMILY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ]*\Z")
KEY = re.compile(r"[a-z][a-z0-9-]*\Z")
REF = re.compile(r"\{([a-z]+)\.([a-z0-9-]+)\}\Z")

TEXT_MIN = 4.5
EDGE_MIN = 3.0          # WCAG 1.4.11, the edge that makes a control recognisable
FILL_MIN = 1.3          # below this a filled button is not told apart from what it sits on
# Consecutive words shared with the export before a passage counts as copied rather than restated.
COPIED_WORDS = 10

# Which inks are read on which grounds. An ink is corrected against every ground it can land on.
GROUNDS = ("background", "surface-container")
PAIRS = (
    ("on-surface", GROUNDS), ("on-surface-variant", GROUNDS), ("error", GROUNDS),
    ("on-primary", ("primary",)), ("on-secondary", ("secondary",)),
    ("on-tertiary", ("tertiary",)), ("on-error", ("error",)),
    ("inverse-on-surface", ("inverse-surface",)),
)
# Roles that may be used as text by a careless caller. They keep their colour, and the DESIGN.md
# says where they cannot carry text.
ACCENTS = ("primary", "secondary", "tertiary")
ROLES = tuple(make_design_md.ROLE_TO_SPEC.values()) + ("inverse-on-surface",)
REQUIRED_ROLES = ("background", "surface-container", "on-surface", "on-surface-variant",
                  "primary", "on-primary", "outline", "error", "on-error")
PROSE = ("overview", "layout", "elevation", "shapes", "components")


class Refused(Exception):
    def __init__(self, reasons):
        super().__init__("\n".join(reasons))
        self.reasons = reasons


# ---------------------------------------------------------------- read

def is_style_export(text):
    """The two marks every export carries and nothing else in this repo does."""
    return bool(re.search(r"^# .+ — Style Reference\s*$", text, re.M)
                and re.search(r"^## Tokens — ", text, re.M))


def sections(text, level):
    """`{heading: body}` for one heading level, fenced code ignored as a place to find headings."""
    out, current, fenced = {}, None, False
    mark = "#" * level + " "
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith(mark):
            current = line[len(mark):].strip()
            out[current] = []
        elif current is not None:
            out[current].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def table(body):
    """The first Markdown table of a section, as a list of dicts."""
    rows = []
    for line in body.splitlines():
        if line.startswith("|"):
            rows.append([c.strip().strip("`") for c in line.strip().strip("|").split("|")])
        elif rows:
            break
    if len(rows) < 3:
        return []
    return [dict(zip(rows[0], r)) for r in rows[2:]]


def bullets(body):
    return dict(re.findall(r"^- \*\*(.+?):\*\* (.+)$", body, re.M))


def doubts(text, colours, radii):
    """Values the export disagrees with itself about. Found here because a person skims past them:
    a real export wrote one colour with six digits in its table and with five everywhere else."""
    out = []
    known = {c["value"] for c in colours.values()}
    written = {h.lower() for h in re.findall(r"#[0-9a-fA-F]+\b", text)}
    for value in sorted(written):
        if len(value) not in (4, 5, 7, 9):
            near = [k for k in sorted(known) if k.startswith(value)]
            out.append(f"`{value}` is not a colour" + (f"; the table has `{near[0]}`" if near else ""))
        elif len(value) == 7 and value not in known:
            out.append(f"`{value}` is used and is not in the colour table")
    extra = sorted(set(re.findall(r"^\s*--radius-[a-z0-9-]+: (\S+);", text, re.M))
                   - set(radii.values()), key=lambda v: float(re.sub(r"[^\d.]", "", v) or 0))
    if radii and extra:
        out.append(f"radii in its CSS and not in its table: {', '.join(extra)}")
    return out


def read_export(text):
    if not is_style_export(text):
        raise ValueError("not a style export: no `# <name> — Style Reference` title and no "
                         "`## Tokens — …` section")
    h2, h3 = sections(text, 2), sections(text, 3)
    colours = {r["Name"]: {"value": r["Value"].lower(), "says": r.get("Role", "")}
               for r in table(h2.get("Tokens — Colors", "")) if HEX.match(r.get("Value", ""))}
    if not colours:
        raise ValueError("the export has a colour section and no readable colour in it: its format "
                         "has changed, and guessing at it would invent the palette")

    fonts = {}
    for heading, body in sections(h2.get("Tokens — Typography", ""), 3).items():
        facts = bullets(body)
        if "Weights" not in facts:
            continue
        name = heading.split(" — ")[0].strip()
        fonts[name] = {
            "suggested": [s.strip() for s in re.split(r",| or ", facts.get("Substitute", ""))
                          if s.strip()],
            "weights": facts["Weights"], "sizes": facts.get("Sizes", ""),
            "lineHeight": facts.get("Line height", ""),
            "letterSpacing": facts.get("Letter spacing", ""), "says": facts.get("Role", "")}

    steps = {r["Role"]: {"size": r.get("Size"), "lineHeight": r.get("Line Height"),
                         "letterSpacing": r.get("Letter Spacing"),
                         "family": r.get("Family"), "weight": r.get("Weight")}
             for r in table(h3.get("Type Scale", ""))}
    title = re.search(r"^# (.+) — Style Reference\s*$", text, re.M).group(1)
    theme = re.search(r"^\*\*Theme:\*\* (.+)$", text, re.M)
    similar = re.findall(r"^- \*\*(.+?)\*\*", h2.get("Similar Brands", ""), re.M)
    radius = {r["Element"]: r["Value"] for r in table(h3.get("Border Radius", ""))}
    return {
        "name": title, "theme": theme.group(1).strip() if theme else None,
        "colors": colours, "fonts": fonts, "steps": steps,
        "spacing": [r["Value"] for r in table(h3.get("Spacing Scale", "")) if r.get("Value")],
        "radius": radius,
        "shadows": {r["Name"]: r["Value"] for r in table(h3.get("Shadows", ""))},
        "layout": bullets(h3.get("Layout", "")),
        "similar": sorted({re.split(r" — | \(", s)[0].strip() for s in similar}),
        "doubts": doubts(text, colours, radius),
    }


def read(args):
    text = args.export.read_text(encoding="utf-8")
    try:
        style = read_export(text)
    except ValueError as exc:
        print(f"✗ {args.export}: {exc}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    # The export is Refero's content: it may be used, not redistributed. Nothing in this folder
    # reaches a commit, the ignore file included.
    (args.out / ".gitignore").write_text("*\n", encoding="utf-8")
    (args.out / "export.md").write_text(text, encoding="utf-8")
    (args.out / "style.json").write_text(json.dumps(style, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    print(f"style.json written -> {args.out / 'style.json'}")
    print(f"  {len(style['colors'])} colours, {len(style['fonts'])} fonts, "
          f"{len(style['steps'])} type steps, {len(style['spacing'])} spacing values, "
          f"{len(style['radius'])} radii")
    empty = [k for k in ("fonts", "steps", "spacing", "radius") if not style[k]]
    if empty:
        print(f"  not found in the export: {', '.join(empty)}")
    if style["shadows"]:
        print(f"  shadows, for the elevation prose (our tokens have no place for them): "
              f"{'; '.join(style['shadows'].values())}")
    for doubt in style["doubts"]:
        print(f"  ? {doubt}")
    return 0


# ---------------------------------------------------------------- fonts

def google_font(family, weights, fetch=None):
    """`ok`, `missing`, `weight` or `unreachable`.

    A 200 is not enough. For `Helvetica Neue`, which is not in the catalogue, the CSS API answers
    200 with a file served from `/l/font`; a catalogue family is served from `/s/<family>/`
    (checked 2026-12-28).
    """
    fetch = fetch or _fetch
    name = urllib.parse.quote_plus(family)
    base = f"https://fonts.googleapis.com/css2?family={name}"
    status, css = fetch(base)
    if status is None or status >= 500 or status in (403, 407, 429):
        return "unreachable"
    if status != 200 or "fonts.gstatic.com/s/" not in css:
        return "missing"
    status, _ = fetch(f"{base}:wght@{';'.join(str(w) for w in sorted(set(weights)))}")
    if status == 200:
        return "ok"
    return "weight" if status == 400 else "unreachable"


def _fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, OSError):
        return None, ""


# ---------------------------------------------------------------- build

def bare(family):
    """The family without the word for its variable file: `Inter Variable` and `InterVariable` are Inter."""
    return re.sub(r"[-_\s]*(?:variable|var|vf)$", "", str(family).strip(), flags=re.I).lower()


def same(a, b):
    return str(a).strip().lower() == str(b).strip().lower()


def pick(entry, source, where, problems):
    """A decision is the name of something the source says, or a value of our own with its reason.

    Returns (value, before, why). There is no third form, so an invented value cannot look like
    one that was read. Nor the other way round: a value the source has is the source's, by whatever
    form it was written, and carries no reason because nothing changed.
    """
    if isinstance(entry, str):
        if entry in source:
            return source[entry], source[entry], ""
        problems.append(f"{where}: `{entry}` is not in the source ({', '.join(source) or 'empty'})")
        return None, None, ""
    if isinstance(entry, dict) and entry.get("value") is not None:
        if not str(entry.get("why", "")).strip():
            problems.append(f"{where}: a value of our own needs a `why`")
        value, origin = entry["value"], entry.get("from")
        if origin is not None and origin not in source:
            problems.append(f"{where}: `from` names `{origin}`, which is not in the source "
                            f"({', '.join(source) or 'empty'})")
            return None, None, ""
        before = source[origin] if origin is not None else next(
            (v for v in source.values() if same(v, value)), None)
        if before is not None and same(before, value):
            return before, before, ""
        return value, before, entry.get("why", "")
    problems.append(f"{where}: neither a name from the source nor {{value, why}}")
    return None, None, ""


def mode_of(colours):
    """`dark` or `light`, from the ground: whichever of black and white reads better on it."""
    ground = colours["background"]
    return "dark" if analyze.contrast("#ffffff", ground) > analyze.contrast("#000000", ground) else "light"


def correct_contrast(colours, changes, problems, group="colors"):
    """Every ink readable on every ground it can land on, moving lightness only."""
    for ink, grounds in PAIRS:
        present = [g for g in grounds if g in colours]
        if ink not in colours or not present:
            continue
        before = colours[ink]
        ratios = {g: analyze.contrast(before, colours[g]) for g in present}
        if min(ratios.values()) >= TEXT_MIN:
            continue
        worst = min(ratios, key=ratios.get)
        fixed, best = analyze.adjust_for_contrast(before, colours[worst], TEXT_MIN)
        if fixed is None or any(analyze.contrast(fixed, colours[g]) < TEXT_MIN for g in present):
            problems.append(f"{group}.{ink}: {before} reaches {best}:1 at most on `{worst}` "
                            f"({colours[worst]}) without changing hue. Choose another colour")
            continue
        colours[ink] = fixed
        said = ", ".join(f"{ratios[g]}:1 on {g}" for g in present)
        changes.append((f"{group}.{ink}", before, fixed,
                        f"text contrast was {said}; {TEXT_MIN}:1 is the minimum"))
    # An ink can also be a ground (`error` under `on-error`), so look again once all have moved.
    for ink, grounds in PAIRS:
        for g in grounds:
            if ink in colours and g in colours and not problems:
                ratio = analyze.contrast(colours[ink], colours[g])
                if ratio < TEXT_MIN:
                    problems.append(f"{group}.{ink} is {ratio}:1 on `{g}` after the corrections")


def palette(entries, source, group, changes, problems):
    """One theme: `{role: hex}` with its contrast corrected, and the colours chosen before the corrections."""
    colours, chosen, found = {}, set(), len(problems)
    for role, entry in entries.items():
        if role not in ROLES:
            problems.append(f"{group}.{role}: not a role ({', '.join(ROLES)})")
            continue
        value, before, why = pick(entry, source, f"{group}.{role}", problems)
        if value is None:
            continue
        if not HEX.match(str(value)):
            problems.append(f"{group}.{role}: `{value}` is not a #rrggbb colour")
            continue
        colours[role] = str(value).lower()
        chosen.add(colours[role])
        if why:
            changes.append((f"{group}.{role}", before or "not in the source", colours[role], why))
    for role in REQUIRED_ROLES:
        if role not in entries:
            problems.append(f"{group}.{role}: missing. If the source has none, give {{value, why}}")
    for ground, ink in (("inverse-surface", "inverse-on-surface"), ("secondary", "on-secondary"),
                        ("tertiary", "on-tertiary")):
        if (ground in colours) != (ink in colours):
            problems.append(f"{group}: `{ground}` and `{ink}` come as a pair")
    if len(problems) == found:
        correct_contrast(colours, changes, problems, group)
    return colours, chosen


def build_tokens(style, plan, fetch=None):
    """adopt.json + style.json -> the tokens, every change recorded, or Refused with all reasons."""
    problems, changes, unreachable = [], [], []
    if not str(plan.get("name", "")).strip():
        problems.append("name: the project's own name is missing")

    source = {k: v["value"] for k, v in style["colors"].items()}
    colours, chosen = palette(plan.get("colors") or {}, source, "colors", changes, problems)
    second, other = None, {}
    if "second_theme" in plan:
        entries = (plan["second_theme"] or {}).get("colors") or {}
        found = len(problems)
        # Named after the first theme's opposite. `background` may be missing: that is said already.
        second = "colors-" + ("light" if "background" in colours and mode_of(colours) == "dark" else "dark")
        other, more = palette(entries, source, second, changes, problems)
        chosen |= more
        if set(entries) != set(plan.get("colors") or {}):
            odd = sorted(set(entries) ^ set(plan.get("colors") or {}))
            problems.append(f"second_theme: the two themes need the same roles, and these are in one only: {', '.join(odd)}")
        elif len(problems) == found and "background" in colours and mode_of(other) == mode_of(colours):
            problems.append(f"second_theme: both grounds are {mode_of(colours)} ({colours['background']}, {other['background']}). "
                            "One theme is light and the other dark")

    typography, used = {}, {}
    fonts = plan.get("fonts") or {}
    for level, entry in (plan.get("typography") or {}).items():
        where = f"typography.{level}"
        if level not in make_design_md.SPEC_LEVELS:
            problems.append(f"{where}: not a level ({', '.join(make_design_md.SPEC_LEVELS)})")
            continue
        step, font = style["steps"].get(entry.get("step")), entry.get("font")
        if step is None:
            problems.append(f"{where}: step `{entry.get('step')}` is not in the source "
                            f"({', '.join(style['steps'])})")
            continue
        if font not in style["fonts"]:
            problems.append(f"{where}: font `{font}` is not in the source "
                            f"({', '.join(style['fonts'])})")
            continue
        if font not in fonts:
            problems.append(f"fonts: no decision for `{font}`, used by {level}")
            continue
        # When the scale says which font and weight a step has, that is a fact like its size.
        if step.get("family") in style["fonts"] and step["family"] != font:
            problems.append(f"{where}: the source sets `{entry['step']}` in `{step['family']}`")
        stated = str(step.get("weight") or "")
        weight = int(stated) if stated.isdigit() else entry.get("weight")
        if entry.get("weight") not in (None, weight):
            problems.append(f"{where}: the source gives `{entry['step']}` weight {weight}. "
                            "Another one goes in `changes.fontWeight`, with a why")
        if not stated.isdigit() and str(weight) not in re.findall(r"\d+", style["fonts"][font]["weights"]):
            problems.append(f"{where}: `{font}` has weights {style['fonts'][font]['weights']} in the "
                            f"source, not {weight}")
        out = {"fontFamily": fonts[font].get("use"), "fontSize": step["size"], "fontWeight": weight, "lineHeight": step["lineHeight"],
               "letterSpacing": step["letterSpacing"]}
        for key, change in (entry.get("changes") or {}).items():
            if key not in ("fontSize", "fontWeight", "lineHeight", "letterSpacing", "textTransform"):
                problems.append(f"{where}.changes: `{key}` cannot be changed here")
                continue
            value, _, why = pick(change, {}, f"{where}.{key}", problems)
            if value is not None:
                changes.append((f"{where}.{key}", out.get(key) or "—", value, why))
                out[key] = value
        out = {k: v for k, v in out.items() if v not in (None, "", "—")}
        if not DIM.match(str(out.get("fontSize", ""))):
            problems.append(f"{where}: `{out.get('fontSize')}` is not a font size")
        if not re.fullmatch(r"\d+(\.\d+)?(px|rem|em)?", str(out.get("lineHeight", "1"))):
            problems.append(f"{where}: `{out['lineHeight']}` is not a line height")
        if not DIM.match(str(out.get("letterSpacing", "0px"))):
            problems.append(f"{where}: `{out['letterSpacing']}` is not a letter spacing")
        if out.get("textTransform", "none") not in ("none", "uppercase", "lowercase", "capitalize"):
            problems.append(f"{where}: `{out['textTransform']}` is not a text transform")
        weight = out.get("fontWeight")
        if not isinstance(weight, int) or not 1 <= weight <= 1000:
            problems.append(f"{where}: `weight` must be a number")
            continue
        typography[level] = out
        used.setdefault(font, set()).add(weight)
    if "body-md" not in (plan.get("typography") or {}):
        problems.append("typography.body-md: missing")

    for font, weights in used.items():
        choice = fonts[font]
        # A source font that is already free may simply be kept. Replacing one is a choice, and a
        # choice needs its second option.
        kept = bool(choice.get("use")) and bare(choice["use"]) == bare(font)
        names = [n for n in dict.fromkeys([choice["use"], choice.get("alternative")]) if n] if kept else [choice.get("use"), choice.get("alternative")]
        if not kept and (not all(names) or names[0] == names[1]
                         or not str(choice.get("why", "")).strip()):
            problems.append(f"fonts.{font}: needs `use`, a different `alternative` and a `why`")
            continue
        for name in names:
            if not FAMILY.match(name):
                problems.append(f"fonts.{font}: `{name}` is not a font family name")
                continue
            state = google_font(name, weights, fetch)
            if state == "missing":
                problems.append(f"fonts.{font}: `{name}` is not in the Google Fonts catalogue")
            elif state == "weight":
                problems.append(f"fonts.{font}: `{name}` has no weight {sorted(weights)}")
            elif state == "unreachable":
                unreachable.append(name)
        if not kept and all(names):
            changes.append((f"font of {', '.join(k for k, v in plan['typography'].items() if v.get('font') == font)}",
                            font, choice["use"], choice.get("why", "")))

    def scale(key, source_values, default):
        out = {}
        for name, entry in (plan.get(key) or default).items():
            value, before, why = pick(entry, source_values, f"{key}.{name}", problems)
            if value is None:
                continue
            if not KEY.match(name) or not DIM.match(str(value)):
                problems.append(f"{key}.{name}: `{value}` is not one dimension")
                continue
            out[name] = px(value[:-2]) if str(value).endswith("px") else value
            if why:
                changes.append((f"{key}.{name}", before or "not in the source", value, why))
        return out

    spacing_source = {v: v for v in style["spacing"]}
    spacing = scale("spacing", spacing_source, {f"s{v[:-2].replace('.', '-')}": v
                                                for v in style["spacing"] if v.endswith("px")})
    rounded = scale("rounded", style["radius"], {})
    if not rounded:
        problems.append("rounded: missing. Name the source's radii, or give {value, why}")

    groups = {"colors": colours, "typography": typography, "rounded": rounded, "spacing": spacing}
    components = plan.get("components") or {}
    for name, props in components.items():
        if not KEY.match(name) or not isinstance(props, dict):
            problems.append(f"components.{name}: not a component")
            continue
        for key, value in props.items():
            ref = REF.match(str(value))
            if ref and ref.group(2) not in groups.get(ref.group(1), {}):
                problems.append(f"components.{name}.{key}: {value} points at nothing")
            elif not ref and (key.lower().endswith("color")
                              or not all(DIM.match(p) for p in str(value).split())):
                problems.append(f"components.{name}.{key}: `{value}` is neither a token reference "
                                "nor a dimension")
        ground, ink = (REF.match(str(props.get(k, ""))) for k in ("backgroundColor", "textColor"))
        if ground and ink:
            for where, c in (("", colours), (f" in `{second}`", other)):
                ratio = analyze.contrast(c.get(ink.group(2)), c.get(ground.group(2)))
                if ratio is not None and ratio < TEXT_MIN:
                    problems.append(f"components.{name}: its text is {ratio}:1 on its own ground{where}")

    prose = plan.get("prose") or {}
    for key in PROSE:
        if not str(prose.get(key, "")).strip():
            problems.append(f"prose.{key}: missing")
    for key in ("do", "dont"):
        if not isinstance(prose.get(key), list) or not prose[key]:
            problems.append(f"prose.{key}: must be a list with at least one rule")
    for item in plan.get("contradictions") or []:
        if not (isinstance(item, dict) and item.get("what") and item.get("decision")):
            problems.append("contradictions: each needs `what` and `decision`")

    for item in plan.get("departures") or []:
        if not (isinstance(item, dict) and item.get("what") and item.get("why")):
            problems.append("departures: each needs `what` and `why`")

    if problems:
        raise Refused(problems)
    # By value, not by name: a colour written as its hex is used as much as one that is named.
    moved = [e.get("from") for c in (plan["colors"], (plan.get("second_theme") or {}).get("colors") or {})
             for e in c.values() if isinstance(e, dict)]
    unused = [n for n, v in source.items() if v not in chosen and n not in moved]
    order = make_design_md.SPEC_LEVELS.index
    groups["typography"] = {k: typography[k] for k in sorted(typography, key=order)}
    if second:
        groups["second"] = {"group": second, "colors": other}
    return {"name": plan["name"], **groups, "components": components, "prose": prose,
            "changes": changes, "contradictions": plan.get("contradictions") or [],
            "departures": plan.get("departures") or [], "unusedColors": unused, "fonts": {f: {"use": fonts[f]["use"], "why": fonts[f].get("why", ""),
                            "alternative": fonts[f].get("alternative") or fonts[f]["use"]}
                      for f in used},
            "unreachable": sorted(set(unreachable))}


def themes(t):
    """`[(group in the tokens, mode, colours)]`: the first theme, and the second when there is one."""
    out = [("colors", mode_of(t["colors"]), t["colors"])]
    if t.get("second"):
        out.append((t["second"]["group"], mode_of(t["second"]["colors"]), t["second"]["colors"]))
    return out


def limits(t):
    """The rules of each theme; one that holds in both is said once, and one that does not says where."""
    found = [(mode, text_limits(c) + surface_limits({**t, "colors": c})) for _, mode, c in themes(t)]
    if len(found) == 1:
        return found[0][1]
    (one, first), (two, second) = found
    return ([rule if rule in second else f"In the {one} theme: {rule}" for rule in first]
            + [f"In the {two} theme: {rule}" for rule in second if rule not in first])


def text_limits(colours):
    """Colours that cannot carry text on a ground, said as a rule rather than left to be found:
    the accents, and the muted ink, which is corrected for the page and not for its inverse."""
    out = []
    pairs = [(role, g) for role in ACCENTS for g in GROUNDS]
    for role, ground in pairs + [("on-surface-variant", "inverse-surface")]:
        if role in colours and ground in colours:
            ratio = analyze.contrast(colours[role], colours[ground])
            if ratio < TEXT_MIN:
                out.append(f"Don't set text in `{role}` on `{ground}`: {ratio}:1, "
                           f"below {TEXT_MIN}:1.")
    return out


def surface_limits(t):
    """What disappears: a filled button on a ground of its own colour, a control edged in a line
    meant for dividers. Both came out of real styles and both looked fine in a token table."""
    c, out = t["colors"], []
    for name, props in t["components"].items():
        ref = REF.match(str(props.get("backgroundColor", "")))
        if not name.startswith("button") or not ref:
            continue
        for ground in GROUNDS:
            ratio = analyze.contrast(c[ref.group(2)], c[ground])
            if ratio < FILL_MIN:
                out.append(f"Don't place `{name}` on `{ground}`: {ratio}:1, it cannot be seen there.")
    ratio = min(analyze.contrast(c["outline"], c[g]) for g in GROUNDS)
    if ratio < EDGE_MIN:
        ink = "on-surface-variant"
        out.append(f"Don't draw the edge of a field or an outlined button in `outline` ({ratio}:1, "
                   f"below {EDGE_MIN:g}:1): it is for dividers. Use `{ink}` or `on-surface`.")
    return out


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def design_md(t):
    lines = ["---", "version: alpha", f"name: {yaml_scalar(t['name'])}",
             f"description: {yaml_scalar('Adapted from a published style reference; not measured')}"]
    for group in ("colors", "rounded", "spacing"):
        if t[group]:
            lines.append(f"{group}:")
            lines += [f"  {k}: {yaml_scalar(v)}" for k, v in t[group].items()]
        if group == "colors":
            if t.get("second"):
                lines.append(f"{t['second']['group']}:")
                lines += [f"  {k}: {yaml_scalar(v)}" for k, v in t["second"]["colors"].items()]
            lines.append("typography:")
            for level, props in t["typography"].items():
                lines.append(f"  {level}:")
                lines += [f"    {k}: {v if isinstance(v, int) else yaml_scalar(v)}"
                          for k, v in props.items()]
    if t["components"]:
        lines.append("components:")
        for name, props in t["components"].items():
            lines.append(f"  {name}:")
            lines += [f"    {k}: {yaml_scalar(v)}" for k, v in props.items()]
    lines.append("---")

    p = t["prose"]
    colour_parts = []
    for group, mode, own in themes(t):
        rows = "\n".join(f"| `{k}` | `{v}` |" for k, v in own.items())
        pairs = "\n".join(f"| `{ink}` on `{g}` | {analyze.contrast(own[ink], own[g])} |"
                          for ink, grounds in PAIRS for g in grounds if ink in own and g in own)
        title = f"### The {mode} theme (`{group}`)\n\n" if t.get("second") else ""
        contrast = "#### Contrast" if t.get("second") else "### Contrast"
        colour_parts.append(f"{title}| Token | Hex |\n|---|---|\n{rows}\n\n{contrast}\n\n| Pair | Ratio |\n|---|---|\n{pairs}")
    colour_text = "\n\n".join(colour_parts)
    if t.get("second"):
        colour_text = ("Two themes, both declared here: neither is derived from the other. A component names a role, "
                       "and each theme gives it its colour.\n\n" + colour_text)
    type_rows = "\n".join(
        f"| `{k}` | {v['fontFamily']} | {v['fontSize']} | {v['fontWeight']} | "
        f"{v.get('lineHeight', '—')} | {v.get('letterSpacing', '—')} |"
        for k, v in t["typography"].items())
    dos = "\n".join(f"- **Do** {d}" for d in p["do"])
    donts = "\n".join([f"- **Don't** {d}" for d in p["dont"]]
                      + [f"- {d}" for d in limits(t)])
    return "\n".join(lines) + f"""

# {t['name']}

**Adapted, not measured.** The values below come from a published style reference, whose roles are
partly an interpretation, and were then changed for this project. Every change and its reason is in
`design-source.md` beside this file.

## Overview

{p['overview']}

## Colors

{colour_text}

## Typography

| Token | Family | Size | Weight | Line height | Tracking |
|---|---|---|---|---|---|
{type_rows}

## Layout

{p['layout']}

## Elevation & Depth

{p['elevation']}

## Shapes

{p['shapes']}

## Components

{p['components']}

## Do's and Don'ts

{dos}
{donts}
"""


def source_md(t, style, url):
    rows = "\n".join(f"| `{cell(k)}` | {cell(a)} | {cell(b)} | {cell(why)} |"
                     for k, a, b, why in t["changes"])
    found = "\n".join(f"- {c['what']} → {c['decision']}" for c in t["contradictions"]) or "- None found."
    unused = ", ".join(t["unusedColors"]) or "none"
    departures = "\n".join(f"- {d['what']}: {d['why']}" for d in t["departures"]) or "- None declared."
    alternatives = "\n".join(
        f"- {f}: kept, it is a free font." if bare(v["use"]) == bare(f) else
        f"- {f}: **{v['use']}** (the other option was {v['alternative']}). {v['why']}"
        for f, v in t["fonts"].items())
    doubtful = "\n".join(f"- {d}" for d in style["doubts"]) or "- None found."
    unchecked = (f"\n**Not checked against Google Fonts** (unreachable): {', '.join(t['unreachable'])}.\n"
                 if t["unreachable"] else "")
    return f"""# Where this design came from, and how far we moved

Started from the **{style['name']}** style on Refero Styles{f' ({url})' if url else ''}. That is
somebody else's brand: this file is the only place where its name belongs, and nothing downstream
reads it. The export itself is not in the repository, because Refero's terms do not allow
redistributing it.

## What changed

| Key | Source | Ours | Why |
|---|---|---|---|
{rows}

Every colour, type, radius and spacing value not in this table is the source's own.
Component paddings and sizes are not compared by the script: they may be the source's or ours.

## Rules of the source we do not follow

{departures}

## Fonts

{alternatives}
{unchecked}
## Contradictions in the source

{found}

Values it is not consistent about, found by the script:

{doubtful}

## Left out

Colours of the source with no role here: {unused}.
"""


def leaks(text, style, terms, kept=()):
    """Brand terms left in a text. Case matters for a one-word name: `Linear` is a brand and
    `linear` is an easing."""
    names = {style["name"], *style["similar"], *terms}
    # `Acme AI` is called `Acme` in its own prose, and `acme-display-variable` is `Acme Display`.
    names.add(style["name"].split()[0])
    # A free font keeps its own name, whatever the source calls its file; a proprietary one was replaced
    # and must be gone. A family we chose is no leak either, when another source font begins like it.
    chosen = {bare(k) for k in kept}
    for font in style["fonts"]:
        if bare(font) in chosen:
            continue
        first = re.split(r"[-\s]", font)[0]
        if len(first) >= 5 and first.lower() not in chosen:
            names.add(first.capitalize())
        names.add(re.split(r" \(", font)[0].strip())
    out = set()
    for name in filter(None, names):
        forms = {name, name.upper()} if " " not in name else {name}
        flags = re.I if " " in name else 0
        if any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", text, flags) for f in forms):
            out.add(name)
    return sorted(out)


def copied(text, export):
    """Passages of COPIED_WORDS or more words taken as they are from the export."""
    def words(s):
        return re.findall(r"[a-z0-9#]+", s.lower())
    src = words(export)
    seen = {tuple(src[i:i + COPIED_WORDS]) for i in range(len(src) - COPIED_WORDS + 1)}
    mine, out, i = words(text), [], 0
    while i <= len(mine) - COPIED_WORDS:
        if tuple(mine[i:i + COPIED_WORDS]) in seen:
            out.append(" ".join(mine[i:i + COPIED_WORDS]))
            i += COPIED_WORDS
        else:
            i += 1
    return out


def preview(t):
    """One page the user can judge: both font options on the real colours of each theme, then what changed."""
    e = html.escape
    swap = {v["use"]: v["alternative"] for v in t["fonts"].values()}
    families = sorted(set(swap) | set(swap.values()))
    weights = ";".join(str(w) for w in sorted({v["fontWeight"] for v in t["typography"].values()}))
    link = "https://fonts.googleapis.com/css2?" + "&".join(
        f"family={urllib.parse.quote_plus(f)}:wght@{weights}" for f in families) + "&display=swap"

    def style_of(level, alt):
        v = t["typography"][level]
        family = swap.get(v["fontFamily"], v["fontFamily"]) if alt else v["fontFamily"]
        css = (f"font-family:'{family}',sans-serif;font-size:{v['fontSize']};"
               f"font-weight:{v['fontWeight']};line-height:{v.get('lineHeight', 'normal')};"
               f"letter-spacing:{v.get('letterSpacing', 'normal')};"
               f"text-transform:{v.get('textTransform', 'none')}")
        return e(css, quote=True)

    def component_css(name, alt, c):
        """The component as declared, never a stand-in: the user approves what they see here."""
        props = t["components"][name]

        def value(key, default):
            ref = REF.match(str(props.get(key, "")))
            return (c if ref.group(1) == "colors" else t[ref.group(1)])[ref.group(2)] if ref else props.get(key, default)
        ref = REF.match(str(props.get("typography", "")))
        ground = value("backgroundColor", None)
        return (style_of(ref.group(2) if ref else "body-md", alt)
                + f";background:{ground or 'transparent'};color:{value('textColor', c['on-surface'])}"
                f";border:1px solid {ground or value('textColor', c['on-surface'])};border-radius:{value('rounded', '0px')}"
                f";padding:{value('padding', '12px 20px')}")

    def column(alt, c):
        names = " + ".join(dict.fromkeys(v["alternative" if alt else "use"]
                                         for v in t["fonts"].values()))
        samples = "".join(
            f'<p class="s" style="{style_of(level, alt)}">'
            f'{e(t["name"]) if level.startswith("h") else "The quick brown fox jumps over 0123456789"}'
            f'</p><small>{level}</small>' for level in t["typography"])
        buttons = "".join(f'<span class="b" style="{component_css(k, alt, c)}">{e(k)}</span> '
                          for k in t["components"] if k.startswith("button"))
        return (f'<section><h2>{"Alternative" if alt else "Recommended"}: {e(names)}</h2>'
                f'<div class="card">{samples}<p class="v" style="{style_of("body-md", alt)}">'
                f'Secondary text, corrected for contrast</p>'
                f'{buttons}'
                f'<span class="x" style="{style_of("body-md", alt)}">Error message</span>'
                f'</div><p>{buttons}</p></section>')

    rows = "".join(f"<tr>{''.join(f'<td>{e(str(x))}</td>' for x in row)}</tr>"
                   for row in t["changes"])
    ref = REF.match(str(t["components"].get("card", {}).get("rounded", "")))
    radius = t["rounded"][ref.group(2)] if ref else "0px"
    def panel(mode, c):
        ink = {"bg": "background", "ink": "on-surface", "muted": "on-surface-variant", "card": "surface-container",
               "line": "outline", "bad": "error", "inv": "inverse-surface", "invink": "inverse-on-surface"}
        style = ";".join(f"--{k}:{c[role]}" for k, role in ink.items() if role in c)
        swatches = "".join(f'<li><i style="background:{v}"></i><b>{e(k)}</b> {v}</li>'
                           for k, v in c.items())
        inverse = (f'<div class="inv" style="{style_of("body-md", False)}">Text on the inverted ground</div>'
                   if "inverse-surface" in c else "")
        title = f"<h2>The {mode} theme</h2>" if t.get("second") else ""
        return (f'<div class="theme" style="{style}">{title}<main>{column(False, c)}{column(True, c)}</main>{inverse}'
                f"<h2>Colours</h2><ul>{swatches}</ul></div>")

    panels = "".join(panel(mode, c) for _, mode, c in themes(t))
    first = t["colors"]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(t['name'])} — style preview</title><link rel="stylesheet" href="{e(link, quote=True)}">
<style>
body{{margin:0;background:{first['background']};color:{first['on-surface']};font:16px/1.5 system-ui}}
.theme,.page{{padding:32px}} .theme{{background:var(--bg);color:var(--ink)}}
h1,h2{{font:600 20px/1.3 system-ui}} small{{color:var(--muted)}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px}}
section{{min-width:0}} .card{{background:var(--card);border:1px solid var(--line);border-radius:{radius};padding:24px;overflow:hidden}}
.s{{margin:16px 0 0;overflow-wrap:anywhere}} .v{{color:var(--muted)}}
.b{{display:inline-block}}
.x{{display:block;margin-top:16px;color:var(--bad)}}
.inv{{margin:24px 0;padding:24px;background:var(--inv);color:var(--invink)}}
ul{{display:flex;flex-wrap:wrap;gap:16px;padding:0;list-style:none}} i{{display:block;width:120px;height:56px;border:1px solid var(--line)}}
li b{{display:block}} .t{{overflow-x:auto}} td,th{{text-align:left;padding:8px 16px 8px 0;border-bottom:1px solid {first['outline']};vertical-align:top}}
</style><div class="page"><h1>{e(t['name'])}</h1></div>{panels}
<div class="page"><h2>What changed from the source</h2><div class="t"><table><tr><th>Key<th>Source<th>Ours<th>Why</tr>{rows}</table></div></div></html>
"""


def build(args, fetch=None):
    style = json.loads((args.out / "style.json").read_text(encoding="utf-8"))
    export = (args.out / "export.md").read_text(encoding="utf-8")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    # A staged file from an earlier run must not survive a run that refuses.
    for name in ("DESIGN.md", "design-source.md", "preview.html"):
        (args.out / name).unlink(missing_ok=True)

    t = build_tokens(style, plan, fetch)
    if t["unreachable"] and not args.fonts_unchecked:
        print(f"✗ Google Fonts could not be reached, so nothing is known about "
              f"{', '.join(t['unreachable'])}. Try again, or pass --fonts-unchecked: the record "
              "will say they were not checked.", file=sys.stderr)
        return 3
    text = design_md(t)
    # Families we chose are not a leak, even when the source uses the same free one elsewhere.
    kept = [v["use"] for v in t["fonts"].values()]
    reasons = [f"brand term left in the DESIGN.md: `{x}`"
               for x in leaks(text, style, plan.get("brand_terms") or [], kept)]
    reasons += [f"copied from the export, restate it: “{x} …”" for x in copied(text, export)]
    if reasons:
        raise Refused(reasons)

    staged = args.out / "DESIGN.md"
    staged.write_text(text, encoding="utf-8")
    problems = make_design_md.check_downstream(staged)
    if problems:
        staged.unlink()
        raise Refused(problems)
    (args.out / "design-source.md").write_text(source_md(t, style, plan.get("source_url")),
                                               encoding="utf-8")
    (args.out / "preview.html").write_text(preview(t), encoding="utf-8")
    print(f"staged -> {staged}\n  {len(t['changes'])} change(s) from the source")
    for key, before, after, why in t["changes"]:
        print(f"  {key}: {before} -> {after} ({why})")
    print(f"  sha256 for the review: {digest(args.out)}")
    print("Next: a second agent's review, then preview.html to the user, then `accept`.")
    return 0


# ---------------------------------------------------------------- accept

def digest(out):
    """Of the DESIGN.md and its record together: a record edited after the review is a new one."""
    return hashlib.sha256(b"\0".join((out / n).read_bytes()
                                     for n in ("DESIGN.md", "design-source.md"))).hexdigest()


def accept(args):
    staged, record = args.out / "DESIGN.md", args.out / "design-source.md"
    if not staged.is_file():
        raise Refused(["nothing is staged: run `build` first"])
    if not args.user_said.strip():
        raise Refused(["--user-said: the user's approval, in their words"])
    review = json.loads(args.review.read_text(encoding="utf-8"))
    if review.get("sha256") != digest(args.out):
        raise Refused(["the review is about another version of these files: review this one"])
    findings = review.get("findings")
    if not isinstance(findings, list):
        raise Refused(["the review has no `findings` list (an empty one means it found nothing)"])
    still_open = [f.get("what", "?") for f in findings if f.get("blocks", True)]
    if still_open:
        raise Refused([f"the second agent's finding is open: {w}" for w in still_open])
    target = args.workflow / "DESIGN.md"
    if target.exists() and not args.replace:
        raise Refused([f"{target} exists. Ask the user, then pass --replace"])
    args.workflow.mkdir(parents=True, exist_ok=True)
    notes = "\n".join(f"- {f.get('what', '')}" for f in findings) or "- Nothing."
    (args.workflow / "design-source.md").write_text(
        record.read_text(encoding="utf-8")
        + f"\n## Review and approval\n\nA second agent compared source and result. It noted:\n\n"
          f"{notes}\n\nThe user, on the preview: “{args.user_said.strip()}”\n", encoding="utf-8")
    shutil.copyfile(staged, target)
    print(f"DESIGN.md written -> {target}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read")
    p.add_argument("export", type=Path)
    p = sub.add_parser("build")
    p.add_argument("plan", type=Path)
    p.add_argument("--fonts-unchecked", action="store_true")
    p = sub.add_parser("accept")
    p.add_argument("--workflow", type=Path, required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--user-said", required=True)
    p.add_argument("--replace", action="store_true")
    for p in sub.choices.values():
        p.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        return {"read": read, "build": build, "accept": accept}[args.cmd](args)
    except Refused as exc:
        for reason in exc.reasons:
            print(f"✗ {reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
