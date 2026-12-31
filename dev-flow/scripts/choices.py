#!/usr/bin/env python3
"""choices.py — the choices that are the user's before there is code: which are missing, and what was recorded for each.

    choices.py list    <root>                    every choice, answered or not (exit 1 while one is missing)
    choices.py record  <root> --choice app --answer web --asked "<the question>" --option web="<as shown>" --option …
                       --user-said "<their words>" [--delegated "<why this one>"]
    choices.py record  <root> --choice app --answer web --assumed "<why>"      an autonomous run: nobody to ask
    choices.py skip    <root> --choice access --why "no story needs an account"    the question does not apply here
    choices.py keep    <root> --shown tracker=github="<the line they read>" --shown … --asked "<the whole message>"
                       --user-said "<their words>" | --from "other: <name>"    an older project: "it stays as it is"
    choices.py recap   <root>                    question, options, answer and words of each, to show to the user whole
    choices.py confirm <root> --user-said "<their words on the recap>" | --assumed "<nobody there>"

A skill that forgets a question used to leave a default behind, and nobody saw it until the product was built. Here a
choice is answered, skipped with a reason, or missing: never silent. Git and the component library keep their own
scripts (git_flow.py, ui_library.py) and are read from there; this one writes the record, not the value in `stack`,
and refuses an answer that differs from it.

No script can tell whether a question was really asked. The user can: that is what the recap is for, and a choice
recorded or changed after their yes asks for it again: that one, the others stay confirmed. `set-phase` refuses the first phase with code until then
(`verify`), on projects that `init_workflow.py` started with `stack_config.choices`. An older one is only told, until
the first `record`, `skip` or `keep` puts it on the list too.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import data_residency  # noqa: E402
import git_flow_gate  # noqa: E402
import meta_io  # noqa: E402
import scaffold_config  # noqa: E402
import ui_library_gate  # noqa: E402

KEY, CONFIRMED = "choices", "choices_confirmed"
# choice: (what it decides, the keys of its answers, may it be skipped with a reason?). Only `access` takes more than one key.
CHOICES = {
    # the first two belong to the steps (steps.py): only on a project that started with them
    "market-check": ("how much of the market to look at before building", ("full", "quick", "none"), False),
    "look-from": ("what the style starts from", ("figma", "images", "site", "refero", "own-file", "preset", "described"), False),
    "app": ("what is being built", ("web", "mobile", "both", "agent"), False),
    "agent": ("an AI agent inside the product", ("eve", "none"), False),
    "shape": ("where the agent lives", ("single-app", "one-app-monorepo", "separate-apps", "agent-only"), False),
    "agent-authority": ("whose agent may use the interface, and what it may do", ("ours", "visitors", "none"), False),
    "residency": ("where the data lives", ("eu", "eu-sovereign", "none"), False),
    "tracker": ("where the work is managed", ("github", "linear", "jira"), False),
    "access": ("how people sign in", ("password", "email-code", "passkey", "social"), True),
    "minimum-age": ("the minimum age to sign up", (), True),   # a number, `none`, or `open` until somebody who knows the law answers
    "services": ("login, database, payments and hosting", (), True),
    "cms": ("content edited by people who do not program", ("sanity", "none"), True),
    "measurement": ("measuring how the product is used", ("yes", "no"), True),
    "scope-rule": ("what lets a new feature in before launch", (), True),
    "plan-scope": ("planning the first version only, or the whole project", ("first_version", "full"), True),
    "stages": ("the points where the work waits for the user's yes", (), True),
    "velocity": ("how much work fits in the first sprint", (), True),
    "forms": ("the form library", ("tanstack-form", "react-hook-form"), True),
    "site-access": ("who can open the site before it is launched", ("members", "anyone"), True),   # on Vercel the first deploy is public
    # asked last, right before the app is created: its own door is scaffold_config.py, and the recap does not wait for it
    "scaffold": ("the configuration the app is created with", ("confirmed", "changes"), False),
}
# What `keep` can take: a value already in use, that a line can show. Not what an agent may do or where the data lives (a permission, four questions).
KEEP = ("app", "agent", "shape", "tracker", "access", "cms", "measurement", "plan-scope", "forms", "site-access")
LISTED_SINCE = "2026-12-30"   # from the day after, a project starts with this list and is asked with every option
# A choice answered for a product without an agent, or for the web only, was answered about another product. When what it was given
# changes, it is asked again. `applies` does the rest: `shape`, `forms` and `agent-authority` appear with the choice that needs them.
DEPENDS = {"agent-authority": ("agent",), "services": ("app", "agent"), "shape": ("app",), "access": ("app",), "cms": ("app",)}
AI = re.compile(r"\b(ai|llm|models?)\b", re.I)
# The choices with no keys of their own: what else the user could have meant, for the recap of a sentence that nobody asked about.
ALSO = {"minimum-age": "another age · anybody can sign up · still to settle with counsel", "services": "another provider for any of them",
        "scope-rule": "other evidence · nothing new before launch · somebody else decides", "stages": "no stop at all · a stop after another version or story",
        "velocity": "more work · less work", "ui": "shadcn/ui · Base UI · MUI · Coss/UI · a registry of your own"}
OTHER = re.compile(r"other: [^\W_][^,:\n]{2,60}")   # an answer that matters and that this list does not have
FRAMEWORKS = {"web": ("next", "monorepo"), "mobile": ("expo-rn", "monorepo"), "both": ("monorepo",), "agent": ("agent",)}


def named(choice: str) -> str:
    """--choice: one of the list, or `other: <what it decides>`."""
    name = " ".join(choice.split())
    if name in CHOICES:
        return name
    if not OTHER.fullmatch(name):
        raise argparse.ArgumentTypeError(f"{choice!r}: one of {', '.join(CHOICES)}, or \"other: <what it decides>\" for an answer that the list does not have")
    if (known := name[7:].lower().replace(" ", "-")) in (*CHOICES, "git", "ui"):
        raise argparse.ArgumentTypeError(f"{known} is on the list: record it there")
    return name


def part(meta: dict, key: str) -> dict:
    got = meta.get(key)
    return got if isinstance(got, dict) else {}


def records(meta: dict) -> dict:
    got = part(part(meta, "stack_config"), KEY)
    # the four answers can be older than this list: they are read where data_residency.py keeps them
    return got if "residency" in got or not (r := data_residency.residency_record(meta)) else {**got, "residency": r}


def strict(meta: dict) -> bool:
    """Did the project start with this list? One that started before is never stopped by it."""
    return KEY in part(meta, "stack_config")


def applies(meta: dict) -> list:
    stack = part(meta, "stack")
    web = stack.get("framework") in ("next", "monorepo") or ui_library_gate.web_before_framework(stack)
    accounts = part(records(meta), "access").get("answer") or stack.get("auth") not in (None, "", "none")
    bridge = web and ui_library_gate.web_ui(stack) == "ui-sdk"   # the only library whose interface an agent can operate
    founder, got = part(meta, "founder"), records(meta)
    steps = "steps" in part(meta, "stack_config")
    off = {c for c in ("market-check", "look-from") if not steps and c not in got}
    if founder and founder.get("decision") != "bypassed":
        off.add("market-check")   # the full check is under way: founder_gate.py follows it
    if stack.get("framework") == "agent" or part(part(meta, "stack_config"), "steps").get("look"):
        off.add("look-from")
    return [c for c in CHOICES if c != "scaffold" and c not in off and not (c == "site-access" and not (web and stack.get("deploy") == "vercel")) and not (c == "shape" and stack.get("agent") != "eve") and not (c == "forms" and not web)
            and not (c == "agent-authority" and not bridge) and not (c == "minimum-age" and not accounts)]


def given(meta: dict, choice: str) -> dict:
    """The answers that `choice` rests on, as they are now. What is not known yet is left out."""
    now = {"agent": value(meta, "agent"), "app": part(records(meta), "app").get("answer")}
    return {d: now[d] for d in DEPENDS.get(choice, ()) if now[d]}


def reopened(meta: dict) -> list:
    """The choices answered before another one changed what they were about."""
    out = []
    for c in applies(meta):
        before, now = part(part(records(meta), c), "given"), given(meta, c)
        changed = [f"{d} was {before[d]}, now it is {now[d]}" for d in before if d in now and before[d] != now[d]]
        if changed and not (c == "services" and part(part(meta, "stack_config"), "service_picks")):
            out.append(f"{c}: {CHOICES[c][0]} — ask again: {'; '.join(changed)}")
    return out


def no_rows(meta: dict, root: Path) -> str | None:
    """An agent may use the interface, and the PRD does not say what it may do."""
    if "agent-authority" not in applies(meta) or part(records(meta), "agent-authority").get("answer") not in ("ours", "visitors"):
        return None
    prd = root / ".workflow" / "PRD.md"
    text = prd.read_text(encoding="utf-8", errors="replace") if prd.is_file() else ""
    section = re.search(r"^## Agent authority\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    rows = re.findall(r"^\s*\|.*\|\s*$", section[1], re.M) if section else []
    return None if len(rows) > 2 else ("agent-authority: PRD.md §Agent authority has no action in it: ask what the agent does alone, what it asks "
                                       "first and what it never does")


def forecast(meta: dict, root: Path) -> str | None:
    """The PRD plans every version, and the setting that the sprints read was left at the first one."""
    prd = root / ".workflow" / "PRD.md"
    if value(meta, "plan-scope") == "full" or not prd.is_file():
        return None
    if not re.search(r"^##+ .*— (forecast|previsione)\s*$", prd.read_text(encoding="utf-8", errors="replace"), re.M | re.I):
        return None
    return ("plan-scope: PRD.md has the stories of the later versions (— forecast), and scrum.plan_scope says first_version: ask which one the "
            "user wants, then write it")


def today(meta: dict, choice: str) -> str:
    """What the project already does about a choice that nobody recorded: with it, one message to the user is enough."""
    stack = part(meta, "stack")
    now = part(meta, "scrum").get("plan_scope") if choice == "plan-scope" else stack.get("agent") if choice == "agent" else (
        value(meta, choice) or stack.get({"access": "auth", "cms": "cms", "measurement": "analytics"}.get(choice, "")))
    return f" (the project says {', '.join(map(str, now)) if isinstance(now, list) else now})" if now else ""


def value(meta: dict, choice: str) -> object:
    """What the project's files say today, where the choice has a place of its own; None elsewhere."""
    stack = part(meta, "stack")
    if choice == "tracker":
        return part(meta, "tracker").get("provider")
    if choice == "plan-scope":
        return part(meta, "scrum").get("plan_scope") or "first_version"
    if choice == "agent":
        return stack.get("agent") or "none"
    return stack.get({"app": "framework", "residency": "data_residency", "forms": "forms"}.get(choice, ""))


def differs(meta: dict, choice: str, answer: str) -> str | None:
    now = value(meta, choice)
    if choice not in ("app", "agent", "residency", "tracker", "forms", "plan-scope"):
        return None
    if choice == "forms" and now is None:
        now = part(part(part(meta, "stack"), "monorepo"), "web").get("forms")
    if now in (FRAMEWORKS[answer] if choice == "app" else (answer,)):
        return None
    field = {"app": "stack.framework", "agent": "stack.agent", "forms": "stack.forms", "plan-scope": "scrum.plan_scope"}.get(choice)
    return f"{choice}: the user's answer is {answer!r}, the project says {now or 'nothing yet'!r}" + (f" (update_meta.py <root> set {field}=…)" if field else "")


def problems(meta: dict, root: Path) -> list:
    """One line for each choice that is missing, contradicted, or answered before another one changed it."""
    out, got = [], records(meta)
    for c in applies(meta):
        r = got.get(c)
        if c == "services" and (picks := part(part(meta, "stack_config"), "service_picks")):   # chosen one by one: data_residency.py pick
            if value(meta, "agent") == "eve" and not any(AI.search(s) for s in picks):
                out.append("services: eve needs an AI provider — never asked (data_residency.py pick --service ai)")
            continue
        if not isinstance(r, dict) or not (r.get("skipped") or r.get("answer") and (r.get("assumed") or r.get("user_said") and (r.get("asked") or r.get("unprompted") or r.get("kept")))):
            out.append(f"{c}: {CHOICES[c][0]} — never asked{today(meta, c)}" + (
                "; until it is answered, this list cannot tell whether the component library and the forms are needed"
                if c == "app" and not part(meta, "stack").get("framework") and not ui_library_gate.applies(meta) else ""))
        elif r.get("answer") and (why := differs(meta, c, r["answer"])):
            out.append(why)
    out += reopened(meta) + [x for x in (no_rows(meta, root), forecast(meta, root)) if x]
    if git_flow_gate.decision(meta).get("model") not in git_flow_gate.MODELS:
        out.append("git: git-flow or free — never asked (git_flow.py decide)")
    passed, why = ui_library_gate.verify(root, meta)
    if not passed:
        out.append(f"ui: {why.splitlines()[0]} (ui_library.py decide)")
    return out


def all_records(meta: dict) -> dict:
    """Every recorded choice, with the two that live elsewhere, in one shape."""
    config, out = part(meta, "stack_config"), {c: r for c, r in records(meta).items() if (c in CHOICES or OTHER.fullmatch(c)) and isinstance(r, dict)}
    if git := git_flow_gate.decision(meta):
        by = part(git, "protections")
        # what changes later on GitHub (verified_at, repository) is not part of the user's choice
        out["git"] = {**{k: git[k] for k in ("user_said", "asked", "assumed", "delegated") if k in git},
                      "answer": str(git.get("model")) + (f", protections turned on by the {by['by']}" if by.get("by") else "")}
    if ui := part(config, "ui_decision"):
        out["ui"] = {**{k: ui[k] for k in ("user_said", "asked", "delegated", "offered", "unprompted") if k in ui},
                     "answer": str(ui.get("ui")) + (f" from {ui['registry']}" if ui.get("registry") else "")}
    for service, r in part(config, "service_picks").items():
        if isinstance(r, dict):
            out[f"service: {service}"] = {**r, "answer": f"{r.get('name')} ({r.get('region')})" + "".join(
                f"; {x['what']}: {x['region']}" for x in r.get("elsewhere") or []) + (f" — together with the others: {r['beside']}" if r.get("beside") else "")}
    for step, r in part(config, "steps").items():   # a step left out is a choice too: steps.py
        if isinstance(r, dict):
            out[f"step {step}"] = {**{k: r[k] for k in ("asked", "user_said", "assumed") if k in r},
                                   "answer": f"not done, because {r.get('why')}" + "".join(f"; {x}" for x in r.get("about") or [])}
    return out


def present(meta: dict) -> bool:
    """Has the user answered anything in this project? Then they are there, and nothing is assumed for them."""
    return any(r.get("user_said") for r in all_records(meta).values())


def unprompted(meta: dict) -> list:
    """The choices taken from a sentence that the user wrote before being asked."""
    return [c for c, r in all_records(meta).items() if r.get("unprompted")]


def waiting(meta: dict) -> list:
    """Those among them that the user has not confirmed: until then they are the agent's reading of a sentence, not a choice."""
    fallen = changed(meta) if part(part(meta, "stack_config"), CONFIRMED).get("user_said") else None
    return unprompted(meta) if fallen is None else [c for c in unprompted(meta) if c in fallen]


def rows(meta: dict) -> dict:
    return {c: {k: v for k, v in r.items() if k != "decided_at"} for c, r in all_records(meta).items() if c != "scaffold"}


def short(x: object) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def digest(meta: dict) -> str:
    return short(rows(meta))


def marks(meta: dict) -> dict:
    """One mark for each choice: a yes on the recap falls only for the choices that changed after it."""
    return {c: short(r) for c, r in rows(meta).items()}


def changed(meta: dict) -> list | None:
    """The choices recorded, changed or taken away after the yes on the recap. None when there is no yes, or it is older than the marks."""
    ok = part(part(meta, "stack_config"), CONFIRMED)
    if ok.get("digest") == digest(meta):
        return []
    seen, now = part(ok, "seen"), marks(meta)
    return [c for c in [*now, *(c for c in seen if c not in now)] if now.get(c) != seen.get(c)] if seen else None


def carry(path: Path, meta: dict) -> None:
    """Before `meta` is written over `path`: says which confirmations fall with this change, and keeps the others."""
    ok = part(part(meta, "stack_config"), CONFIRMED)
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    was = part(part(old, "stack_config"), CONFIRMED)
    if not ok or ok.get("at") != was.get("at"):   # no yes yet, or a new one
        return
    before = changed(old)
    if before == [] and "seen" not in ok:
        ok["seen"] = marks(old)
    fallen = changed(meta)
    if new := [c for c in fallen or [] if c not in (before or [])]:
        kept = len([c for c in part(ok, "seen") if c not in fallen])
        print(f"⚠ The yes on the recap ({ok.get('at')}) does not hold any more for: {', '.join(new)}. It holds for the other {kept}. "
              "Show the user `choices.py recap`, which puts what changed first, and record their yes with `confirm`", file=sys.stderr)


def recap(meta: dict, root: Path) -> str:
    got, lines, ok = all_records(meta), [], part(part(meta, "stack_config"), CONFIRMED)
    fallen = changed(meta) if ok.get("user_said") else None
    same = [c for c in got if c not in fallen and c != "scaffold"] if fallen else []   # with a yes that still holds: one line each
    alone, brief = [c for c in unprompted(meta) if c not in same], []
    away = data_residency.outside(meta)
    if value(meta, "residency") in ("eu", "eu-sovereign") and part(records(meta), "services").get("answer") and not part(part(meta, "stack_config"), "service_picks"):
        away.append("services: recorded without where each keeps its data (data_residency.py pick)")
    if away:
        lines += ["## You chose the EU. This data does not stay there, or nobody has checked", "", *(f"- ⚠ {x}" for x in away), ""]
    if same:
        lines += [f"## What changed after your yes of {ok.get('at')}: only this needs a new one", ""]
        lines += [*(f"- No longer among the choices: {c}" for c in fallen if c not in got), ""] if any(c not in got for c in fallen) else []
    if alone:
        lines += ["## Taken from what you wrote, without asking you: check them one by one", ""]
    for c in [*alone, *(x for x in [*CHOICES, *(x for x in got if x not in CHOICES)] if x not in alone)]:
        if (alone or away) and c not in alone and "## The other choices" not in lines:
            lines += ["## The other choices", ""]
        r = got.get(c)
        if not r:
            continue
        what = {"git": "how the project uses Git", "ui": "the component library"}.get(c) or (CHOICES[c][0] if c in CHOICES else c[7:] if c.startswith("other: ") else c)
        if c in same:
            brief.append(f"- {what[0].upper()}{what[1:]}: {r.get('answer') or 'not needed'}")
            continue
        lines.append(f"### {what[0].upper()}{what[1:]}: {r.get('answer') or 'not needed'}")
        if c == "minimum-age" and r.get("answer") == "open":
            lines.append("- ⚠ Still to settle, before anybody can sign up: the age the law asks for changes from country to country")
        shown = part(r, "asked")
        if r.get("skipped"):
            lines.append(f"- ⚠ Not asked, because: {r['skipped']}")
        elif r.get("assumed"):
            lines.append(f"- ⚠ Decided by the agent, nobody was asked: {r['assumed']}")
        elif r.get("unprompted"):
            lines += [f"- Your words: «{r.get('user_said')}» ({r['unprompted']})", "- ⚠ You were not asked. Is this what you meant?"]
            keys = CHOICES[c][1] if c in CHOICES else ()
            lines.append("- It could also be: " + (" · ".join(k for k in keys if k not in str(r.get("answer")).split(", ")) or ALSO.get(c, "something else: say it")))
        elif r.get("kept"):
            lines += [f"- It was already so, and you were shown: «{part(r, 'kept').get('line')}»", f"- Your words: «{r.get('user_said')}»",
                      "- ⚠ You were shown no alternative. It could also be: " + " · ".join(k for k in CHOICES[c][1] if k not in str(r.get("answer")).split(", "))]
        else:
            lines.append(f"- Question: {shown['question']}" if shown.get("question") else "- ⚠ The question was not recorded: is this what you chose?")
            labels = [str(o.get("label")) for o in shown.get("options") or [] if isinstance(o, dict)] or [str(x) for x in r.get("offered") or []]
            if labels:
                lines.append("- Options shown: " + " · ".join(labels))
            lines.append(f"- Your words: «{r.get('user_said')}»")
            if shown.get("outside"):
                lines.append(f"- ⚠ It was not among the options: «{shown['outside']}» was read as this answer. Is it right?")
            if c == "scaffold":
                lines.append("- What was confirmed: " + " · ".join(f"{k} {scaffold_config.shown(v)}" for k, v in part(r, "given").items()))
            if r.get("delegated"):
                lines.append(f"- ⚠ You left it to the agent, which chose this because: {r['delegated']}")
        lines.append("")
    if brief:
        lines += ["## Already confirmed, and not changed", "", *brief, ""]
    left = problems(meta, root)
    if left:
        lines += ["### Still missing", *(f"- {x}" for x in left), ""]
    return "\n".join(lines).rstrip() or "nothing recorded yet"


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    if not strict(meta):
        return True, "a project older than this list"
    left = problems(meta, root)
    if left:
        return False, "\n".join(left)
    ok = part(part(meta, "stack_config"), CONFIRMED)
    if ok.get("digest") != digest(meta):
        which = changed(meta)
        return False, (f"a choice was recorded or changed after the user confirmed the recap{': ' + ', '.join(which) if which else ''}." if ok else
                       "the user has not seen the recap of their choices.")
    return True, "every choice answered, and the recap confirmed"


def remedy(root: Path) -> str:
    me = f"python3 {Path(__file__).resolve()}"
    return (f"  Fix: ask what is missing (dev-flow/references/stack-decisions.md §The list of choices) and record each with\n"
            f"       {me} record {root} --choice <name> --answer <key> --asked \"<the question>\" --option <key>=\"<as shown>\" … --user-said \"<their words>\"\n"
            f"       or, when the user had already written the answer: --unprompted \"<link to the message, or the file>\" in place of --asked and --option\n"
            f"       or {me} skip {root} --choice <name> --why \"<why it does not apply>\"\n"
            f"       then show the user the whole of `{me} recap {root}` and record their yes:\n"
            f"       {me} confirm {root} --user-said \"<their words>\"")


def listing(meta: dict, root: Path) -> str:
    """Every choice with its state: asked, assumed, left to the agent, skipped, or missing."""
    lines = []
    wait = waiting(meta)
    for c, r in all_records(meta).items():
        if r.get("unprompted"):
            lines.append(f"  {'?' if c in wait else '✓'} {c}: {r.get('answer')} — the user's own sentence, not asked"
                         + (": it counts only after their yes on the recap" if c in wait else ", confirmed"))
            continue
        state = (f"skipped: {r['skipped']}" if r.get("skipped") else
                 f"{r.get('answer')} — " + ("ASSUMED, nobody was asked" if r.get("assumed") else "left to the agent" if r.get("delegated") else
                                             "asked, and answered outside the options" if part(r, "asked").get("outside") else
                                             "asked" if r.get("asked") else "kept as it was, with the user's yes and no alternative shown" if r.get("kept") else "the user's words, their question was not recorded"))
        lines.append(f"  ✓ {c}: {state}")
    return "\n".join(lines + [f"  ✗ {x}" for x in problems(meta, root)])


def note(meta: dict, root: Path, code: bool) -> str | None:
    """For show_state.py. Before there is code, the whole list: a missing question is seen while it is cheap to ask.
    After, a recap that nobody has read yet, and what a later choice has opened again."""
    if part(part(meta, "stack_config"), CONFIRMED).get("assumed"):
        return "Choices: confirmed by nobody, an autonomous run — show the user the whole of `choices.py recap` as soon as they are there"
    if code:   # an agent can arrive late: what it reopens is said, and stops nothing
        late = reopened(meta) + [x for x in (no_rows(meta, root), forecast(meta, root)) if x]
        if "agent-authority" in applies(meta) and "agent-authority" not in records(meta):
            late.append(f"agent-authority: {CHOICES['agent-authority'][0]} — never asked")
        late += [f"{c}: taken from a sentence of the user, who has not confirmed it — ask it, or show them the recap" for c in waiting(meta)]
        if (which := changed(meta)) and any(c not in waiting(meta) for c in which):
            late.append(f"changed after the user's yes on the recap: {', '.join(which)} — show them `choices.py recap`, then `confirm`")
        return "Choices: to ask the user now. Nothing is blocked\n" + "\n".join(f"  ✗ {x}" for x in late) if late else None
    if strict(meta) and verify(root, meta)[0]:
        return None
    return (("Choices: the first code is refused until all are settled and the user has confirmed the recap. Ask now, not at the scaffold"
             if strict(meta) else "Choices: this project began before they were recorded one by one. Nothing is blocked; ask what was never asked")
            + " (dev-flow/references/stack-decisions.md §The list of choices)\n" + listing(meta, root))


def change(root: Path, edit) -> dict:
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        raise ValueError(f"no .workflow/meta.json in {root}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        edit(meta, now)
        meta["updated_at"] = now
        carry(path, meta)
        meta_io.write_json(path, meta)
    return meta


def either(said: str, assumed: str) -> None:
    if bool(said) == bool(assumed):
        raise ValueError("give either --user-said (the user's own words) or --assumed (nobody to ask), never both")


def shown(question: str, options: list, answers: list, keys: tuple, out: str = "", said: str = "") -> dict:
    """asked.shown, where one option can hold several answers: email-code,passkey="Code by email, plus a passkey"."""
    joined = lambda k: ",".join(sorted(p.strip() for p in k.split(",")))  # noqa: E731
    options = [joined(k) + eq + label for k, eq, label in (o.partition("=") for o in options)]
    names = {o.partition("=")[0] for o in options}
    if odd := sorted({p for n in names for p in n.split(",")} - set(keys)):
        raise ValueError(f"--option {', '.join(odd)}: one of {', '.join(keys)}, or more than one separated by commas")
    whole = joined(",".join(answers))
    if whole in names:
        return asked.shown(question, options, whole, tuple(names), out=out, said=said)
    if out:   # one answer at a time can be missing from the options: the words name that one
        asked.outside(out, said, all(x in names for x in answers))
    rows = [asked.shown(question, options, x, (*keys, *names), out="" if x in names else out, said=said) for x in answers]
    return next((r for r in rows if r.get("outside")), rows[0])


def own_words(a: argparse.Namespace, said: str) -> str:
    """Where the user wrote `said` before being asked. ValueError when it cannot stand in for the question."""
    source = a.unprompted.strip()
    if a.asked or a.option or a.delegated or a.outside:
        raise ValueError("--unprompted is for an answer that came before the question: no --asked, --option, --delegated or --outside with it")
    if a.choice == "residency":
        raise ValueError("residency is four questions and one sentence does not answer them: data_residency.py decide")
    if a.choice == "scaffold":
        raise ValueError("a sentence written before cannot confirm a configuration that the user had not seen: show it (scaffold_config.py)")
    return asked.own_words(source, said, a.root)


def record(a: argparse.Namespace) -> str:
    said, assumed, keys = a.user_said.strip(), a.assumed.strip(), CHOICES[a.choice][1] if a.choice in CHOICES else ()
    either(said, assumed)
    answers = [x.strip() for x in a.answer.split(",") if x.strip()] if a.choice == "access" else [a.answer.strip()]
    if not answers or not all(answers) or keys and set(answers) - set(keys):
        raise ValueError(f"--answer {a.answer!r}: one of {', '.join(keys)}" if keys else "--answer is empty")
    if a.choice == "minimum-age" and not re.fullmatch(r"\d{1,2}|none|open", answers[0]):
        raise ValueError(f"--answer {a.answer!r}: the age as a number, `none` when anybody can sign up, or `open` when it still has to be settled")
    if a.choice == "scaffold" and answers != ["confirmed"]:
        raise ValueError("write what they changed in stack, show the configuration again (scaffold_config.py) and record the answer to that one")
    row: dict = {"answer": ", ".join(answers)}
    if assumed:
        if a.asked or a.option or a.delegated or a.unprompted or a.outside:
            raise ValueError("--assumed is for a run where nobody was asked: no --asked, --option, --delegated, --unprompted or --outside with it")
        row["assumed"] = assumed
    elif a.unprompted:
        row.update(unprompted=own_words(a, said), user_said=said)
    else:
        if keys and a.choice != "residency":
            row["asked"] = shown(a.asked, a.option, answers, keys, a.outside, said)
        else:   # an open question, or four with a yes or a no: what was shown is kept as it was
            options = [{"key": k.strip(), "label": " ".join(v.split())} for k, _, v in (o.partition("=") for o in a.option)]
            if any(not o["key"] or not o["label"] for o in options):
                raise ValueError('--option: write KEY="the option as the user read it"')
            if a.outside:
                raise ValueError(f"--outside is for a choice with fixed options: {a.choice} takes any answer as it is")
            row["asked"] = {"question": asked.question(a.asked), "options": options}
        row["user_said"] = said
        if a.delegated:
            row["delegated"] = a.delegated.strip()

    def edit(meta: dict, now: str) -> None:
        why = differs(meta, a.choice, row["answer"])
        if why:
            raise ValueError(f"{why}. Write the value first, or correct the answer")
        if assumed and a.choice in ("market-check", "look-from") and present(meta):
            raise ValueError(f"the user has answered other questions of this project, so they are there: ask them {a.choice}")
        if a.choice == "scaffold":
            if why := scaffold_config.refusal(meta, " ".join(a.asked.split()) if said else " ".join(map(str, scaffold_config.config(meta).values()))):
                raise ValueError(why)
            row["given"] = scaffold_config.config(meta)
        if a.unprompted and any(x.startswith(f"{a.choice}: ") for x in reopened(meta)):
            raise ValueError(f"{a.choice} was opened again by a later choice: a sentence written before does not answer it. {asked.ASK}")
        at = asked.when(a.decided_at, records(meta).get(a.choice), {"answer": row["answer"], "user_said": said}, now)
        meta.setdefault("stack_config", {}).setdefault(KEY, {})[a.choice] = {**row, **({"given": g} if (g := given(meta, a.choice)) else {}),
                                                                             "decided_at": at}
    change(a.root, edit)
    return f"{a.choice}: {row['answer']}" + (" — assumed, nobody was asked" if assumed else
                                         " — not asked: it counts only after the user's yes on the recap" if a.unprompted else "")


def keep(a: argparse.Namespace) -> str:
    """The user saw what an older project already does, line by line, and said that it stays. Never recorded as asked."""
    rows = {}
    for s in a.shown:
        c, _, rest = s.partition("=")
        answer, eq, line = rest.partition("=")
        c, line = c.strip(), " ".join(line.split())
        answers = [x.strip() for x in answer.split(",") if x.strip()] if c == "access" else [answer.strip()]
        if c not in KEEP:
            raise ValueError(f"--shown {s!r}: one of {', '.join(KEEP)}. Anything else is asked with its own question")
        if not eq or not answers or set(answers) - set(CHOICES[c][1]):
            raise ValueError(f'--shown {s!r}: write {c}=ANSWER="the line as the user read it", ANSWER one of {", ".join(CHOICES[c][1])}')
        if len(line.split()) < 2:
            raise ValueError(f"--shown {c}: {line!r} is not the line the user read: it says what the choice is and its value")
        if c in rows:
            raise ValueError(f"--shown {c} is there twice")
        rows[c] = (", ".join(answers), line)
    if a.source and (a.asked or a.user_said or a.decided_at):
        raise ValueError("--from takes the message, the words and the date from that record: no --asked, --user-said or --decided-at with it")

    def edit(meta: dict, now: str) -> None:
        if str(meta.get("created_at") or "")[:10] > LISTED_SINCE or "steps" in part(meta, "stack_config"):
            raise ValueError(f"this project started with the list of choices: each one is asked with its options. {asked.ASK}")
        if a.source:
            old = part(records(meta), a.source)
            shown_ = part(old, "asked")
            if not a.source.startswith("other: ") or not shown_ or not old.get("user_said"):
                raise ValueError(f"--from {a.source!r}: not a record `other: …` with a question and the user's words")
            text = " ".join([str(shown_.get("question")), *(str(o.get("label")) for o in shown_.get("options") or [] if isinstance(o, dict))])
            said, at = str(old["user_said"]), str(old.get("decided_at") or now)
        else:
            text, said = asked.question(a.asked), a.user_said.strip()
            if not said:
                raise ValueError("--user-said is missing: the user's own words on what they were shown")
            at = asked.when(a.decided_at, None, {}, now)
        again = [x.partition(":")[0] for x in reopened(meta)]
        for c, (answer, line) in rows.items():
            if c not in applies(meta):
                raise ValueError(f"{c} does not concern this project today: leave it out")
            if line not in text:
                raise ValueError(f"{c}: the user did not read «{line}» in that message. What they were not shown is still to ask")
            if part(part(records(meta), c), "asked"):
                raise ValueError(f"{c} was already asked, with its options: that record stays")
            if c in again:
                raise ValueError(f"{c} was opened again by a later choice: ask it with the new fact")
            now_ = part(meta, "stack").get({"cms": "cms", "measurement": "analytics"}.get(c, ""))
            if why := differs(meta, c, answer) or (f"{c}: the line says {answer!r}, the project says {now_!r}"
                                                    if now_ not in (None, "", [], "none") and answer in ("none", "no") else None):
                raise ValueError(f"{why}. Only what the project already does can be kept: ask it")
            meta.setdefault("stack_config", {}).setdefault(KEY, {})[c] = {
                "answer": answer, "kept": {"line": line, **({"from": a.source} if a.source else {"message": text})}, "user_said": said,
                **({"given": g} if (g := given(meta, c)) else {}), "decided_at": at}
    change(a.root, edit)
    return "kept as they were, with the user's yes: " + ", ".join(f"{c} {v[0]}" for c, v in rows.items())


def skip(a: argparse.Namespace) -> str:
    if a.choice not in CHOICES:
        raise ValueError("an answer outside the list is recorded or left out: there is nothing to skip")
    if not CHOICES[a.choice][2]:
        raise ValueError(f"{a.choice} applies to every project that has it on the list: ask it")
    if not a.why.strip():
        raise ValueError("--why is empty: the user reads it in the recap")
    change(a.root, lambda meta, now: meta.setdefault("stack_config", {}).setdefault(KEY, {}).__setitem__(
        a.choice, {"skipped": a.why.strip(), **({"given": g} if (g := given(meta, a.choice)) else {}), "decided_at": now}))
    return f"{a.choice}: not needed — {a.why.strip()}"


def confirm(a: argparse.Namespace) -> str:
    said, assumed = a.user_said.strip(), a.assumed.strip()
    either(said, assumed)

    def edit(meta: dict, now: str) -> None:
        if assumed and present(meta):
            raise ValueError("the user has answered other questions of this project, so they are there: show them the recap and record their words")
        if left := problems(meta, a.root):
            raise ValueError("not everything is settled:\n  " + "\n  ".join(left))
        alone, named = waiting(meta), {x.strip() for x in a.unprompted.split(",") if x.strip()}
        if set(alone) - named or named - set(unprompted(meta)):
            raise ValueError(f"taken from the user's sentences without asking: {', '.join(alone) or 'none'}. Show them these first, each with its sentence, "
                             f"and pass --unprompted with exactly the ones they confirmed. Ask the others and record the answer")
        meta.setdefault("stack_config", {})[CONFIRMED] = {**({"user_said": said} if said else {"assumed": assumed}), "digest": digest(meta), "seen": marks(meta), "at": now}
    change(a.root, edit)
    return "recap " + ("confirmed by the user" if said else "not seen by anybody: show it to the user as soon as they are there")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = {x: sub.add_parser(x) for x in ("list", "record", "skip", "keep", "recap", "confirm")}
    for p in c.values():
        p.add_argument("root", type=Path)
    for x in ("record", "skip"):
        c[x].add_argument("--choice", required=True, type=named, metavar="NAME", help=f"{', '.join(CHOICES)}, or \"other: <what it decides>\"")
    c["record"].add_argument("--answer", required=True, help="the key of the answer; for access, more than one separated by commas")
    c["record"].add_argument("--asked", default="", metavar="QUESTION", help="the question, as the user read it")
    c["record"].add_argument("--option", action="append", default=[], metavar="KEY=LABEL", help="once for each option shown, as the user read it. For access, one option can hold more: email-code,passkey=\"…\"")
    c["record"].add_argument("--delegated", default="", metavar="WHY", help="the user left the choice to you: why this one")
    c["record"].add_argument("--unprompted", default="", metavar="SOURCE",
                             help="the user had written the answer before being asked: the link to that message, or the file that holds it. "
                                  "A chat has no link: keep what the user wrote in a file of .workflow/_source/ and pass that one")
    c["confirm"].add_argument("--unprompted", default="", metavar="CHOICES", help="the choices taken from their sentences that the user confirmed, separated by commas")
    asked.add_when(c["record"])
    asked.add_outside(c["record"])
    c["skip"].add_argument("--why", required=True)
    c["keep"].add_argument("--shown", action="append", required=True, metavar="CHOICE=ANSWER=LINE",
                           help="once for each choice the user was shown with its value today: the line as they read it, which must be in the message")
    c["keep"].add_argument("--asked", default="", metavar="MESSAGE", help="the whole message that the user answered")
    c["keep"].add_argument("--user-said", default="")
    c["keep"].add_argument("--from", dest="source", default="", metavar="NAME", help="the record `other: …` that already holds the message and the words")
    asked.add_when(c["keep"])
    for x in ("record", "confirm"):
        c[x].add_argument("--user-said", default="")
        c[x].add_argument("--assumed", default="", help="autonomous run: why nobody was asked")
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("record", "skip", "keep", "confirm"):
            print({"record": record, "skip": skip, "keep": keep, "confirm": confirm}[a.cmd](a))
            return 0
        path = a.root / ".workflow" / "meta.json"
        if not path.is_file():
            raise ValueError(f"no .workflow/meta.json in {a.root}")
        meta = meta_io.load_or_exit(path)
        if a.cmd == "recap":
            print(recap(meta, a.root))
            return 0
        print(listing(meta, a.root))
        return 1 if problems(meta, a.root) else 0
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
