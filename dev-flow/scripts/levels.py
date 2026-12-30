#!/usr/bin/env python3
"""levels.py — which model and effort serve each level of work, in this project, for each coding agent.

    levels.py show   <root> --level light|standard|deep [--agent claude] [--second]
                                          the model, the effort, and how that agent is told; --second: for a second opinion
    levels.py decide <root> --agent claude --light MODEL EFFORT --standard MODEL EFFORT --deep MODEL EFFORT
                     --user-said "<the user's own words>" [--second-agent codex]
                                          once per agent the project uses; `inherit` is a model, `default` an effort
    levels.py decide <root> --as-session  --user-said "…" | --assumed "<why nobody was asked>"
                     with --user-said: --asked "<the question>" --option levels="<as shown>" --option as-session="<as shown>"
                                          no choice: the session's own model at every level, only the effort changes
    levels.py status <root>               exit 1 while nobody has answered

The skills name a level and never a model: what each level is for is in references/levels.md. The answer lives in
`meta.json#stack_config.work_levels`. No answer never blocks anything: every level is then the session's model. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import meta_io  # noqa: E402

LEVELS = ("light", "standard", "deep")
KEY = "work_levels"
ANSWERS = ("levels", "as-session")   # a model for each level, the proposed ones or others; or the session's own everywhere
INHERIT, DEFAULT = "inherit", "default"
SESSION = {"light": "low", "standard": "medium", "deep": "high"}   # the efforts when nobody has chosen
# they end up on a command line: no spaces, no quotes, nothing that starts like an option
MODEL = re.compile(r"[A-Za-z0-9][\w.:/@#+\[\]=-]{0,99}")
EFFORT = re.compile(r"[a-z][a-z0-9-]{0,19}")
AGENT = re.compile(r"[a-z][a-z0-9-]{0,29}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

# For each agent: (flag of the model, flag of the effort) for a whole run, then what to do for a subagent. Read on the
# vendors' pages, listed with their dates in references/levels.md. None: that agent has no such setting there.
RUN = {
    "claude": ("--model {}", "--effort {}"),
    "codex": ("--model {}", "-c model_reasoning_effort={}"),
    "copilot": ("--model {}", None),
    "gemini": ("--model {}", None),
    "opencode": ("--model {}", "#{}"),   # a suffix of the model
}
SUBAGENT = {
    "claude": "the Agent tool's `model` (an alias, not a full id) and `effort`; or `model` and `effort` in .claude/agents/<name>.md",
    "codex": "the model and reasoning effort asked for when it is spawned; or `model` and `model_reasoning_effort` in .codex/agents/<name>.toml",
    "copilot": "`model` in the custom agent's file; it has no effort",
    "cursor": "`model` in .cursor/agents/<name>.md, with the effort in brackets: `<model>[effort=<effort>]`",
    "gemini": "`model` in .gemini/agents/<name>.md; it has no effort",
    "opencode": "`model` in the agent's own configuration",
}


def here() -> str | None:
    """The agent this runs in, when it says so. Claude Code sets CLAUDECODE in every shell it opens."""
    return "claude" if os.environ.get("CLAUDECODE") else None


def chosen(meta: dict) -> dict:
    config = meta.get("stack_config")
    got = config.get(KEY) if isinstance(config, dict) else None
    return got if isinstance(got, dict) else {}


def pick(meta: dict, level: str, agent: str | None) -> tuple[str, str, bool]:
    """(model, effort, did the project choose it?)"""
    agents = chosen(meta).get("agents")
    row = agents.get(agent) if isinstance(agents, dict) else None
    got = row.get(level) if isinstance(row, dict) else None
    if isinstance(got, dict) and MODEL.fullmatch(str(got.get("model"))) and EFFORT.fullmatch(str(got.get("effort"))):
        return got["model"], got["effort"], True
    return INHERIT, SESSION[level], False


def flags(agent: str, model: str, effort: str) -> tuple[str, list]:
    """The options for a run of this agent, and what could not be said with them."""
    if agent not in RUN:
        return "", [f"how {agent} takes a model for one run is not known here: read its documentation (references/levels.md)"]
    (m, e), out, left = RUN[agent], [], []
    if model == INHERIT and agent == "opencode" and effort != DEFAULT:
        return "", ["opencode writes the effort inside the model's name: with no model chosen it cannot be set"]
    if model != INHERIT:
        name = model + (e.format(effort) if e and e.startswith("#") and effort != DEFAULT else "")
        out.append(m.format(shlex.quote(name)))
    if effort != DEFAULT and not (e or "").startswith("#"):
        if e:
            out.append(e.format(effort))
        else:
            left.append(f"{agent} has no option for the effort of one run: it stays the one in its own settings")
    return " ".join(out), left


def show(meta: dict, level: str, agent: str | None, second: bool = False) -> str:
    other = chosen(meta).get("second_agent")
    lines = []
    if second and isinstance(other, str) and AGENT.fullmatch(other):
        if other != agent:
            lines.append(f"the project wants second opinions from {other}. It cannot be started from here: use {agent or 'your own agent'} "
                         "at the same level, and say so in the outcome")
        agent = other
    if not agent:
        raise ValueError("--agent is missing: the coding agent that will do the work, e.g. codex")
    model, effort, ours = pick(meta, level, agent)
    got, left = flags(agent, model, effort)
    said = "chosen for this project" if ours else "nobody has chosen for this agent: the session's own model"
    return "\n".join([f"{level}: {agent} · model {model} · effort {effort} ({said})", f"a run: {got or 'no option to add'}",
                      f"a subagent: {SUBAGENT.get(agent, 'read its documentation (references/levels.md)')}",
                      *(f"cannot be set: {x}" for x in left), *lines, f"record it: --by {level}:{agent}/<model>/<effort>, as it really ran"])


def decide(root: Path, agent: str | None, rows: dict, second: str | None, said: str, assumed: str,
           question: str = "", options: list | None = None) -> str:
    if bool(said) == bool(assumed):
        raise ValueError("give either --user-said (the user's own words) or --assumed (nobody to ask), never both")
    if assumed and (question or options):
        raise ValueError("--assumed is for a run where nobody was asked: --asked and --option go with --user-said")
    shown = asked.shown(question, options or [], "levels" if rows else "as-session", ANSWERS) if said else None
    if EMAIL.search(said + assumed + json.dumps(shown, ensure_ascii=False)):
        raise ValueError("the words hold an email address, and this file is committed: leave it out")
    if rows and assumed:
        raise ValueError("a model is never assumed: it changes what the user pays. Without them, only --as-session")
    if rows and (set(rows) != set(LEVELS) or not agent):
        raise ValueError("--agent, --light, --standard and --deep go together")
    if any(x and not AGENT.fullmatch(x) for x in (agent, second)):
        raise ValueError("an agent is one lowercase word: claude, codex, copilot, cursor, gemini, opencode")
    for level, (model, effort) in rows.items():
        if not MODEL.fullmatch(model) or not EFFORT.fullmatch(effort):
            raise ValueError(f"--{level} {model!r} {effort!r}: a model as its agent writes it, or `inherit`; an effort in one word, or `default`")
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        raise ValueError(f"no .workflow/meta.json in {root}: outside dev-flow say the level to the agent you start, nothing is recorded")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        old = chosen(meta)
        record = {"agents": dict(old.get("agents") or {}) if rows else {}}   # one agent at a time: the others stay
        if rows:
            record["agents"][agent] = {lv: {"model": m, "effort": e} for lv, (m, e) in rows.items()}
        if second or (rows and old.get("second_agent")):
            record["second_agent"] = second or old["second_agent"]
        record.update({"user_said": said, "asked": shown} if said else {"assumed": assumed})
        record["decided_at"] = asked.when("", old, {"user_said": said, "agents": record["agents"]}, now)
        meta.setdefault("stack_config", {})[KEY] = record
        meta["updated_at"] = now
        meta_io.write_json(path, meta)
    return f"levels: {'chosen for ' + ', '.join(sorted(record['agents'])) if rows else 'as the session'}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("--level", required=True, choices=LEVELS)
    s.add_argument("--second", action="store_true", help="for a second opinion")
    d = sub.add_parser("decide")
    for level in LEVELS:
        d.add_argument(f"--{level}", nargs=2, metavar=("MODEL", "EFFORT"))
    d.add_argument("--as-session", action="store_true")
    d.add_argument("--second-agent")
    asked.add_arguments(d, ANSWERS)
    d.add_argument("--user-said", default="")
    d.add_argument("--assumed", default="")
    for p in (s, d):
        p.add_argument("--agent", default=here())
    for p in (s, d, sub.add_parser("status")):
        p.add_argument("root", type=Path)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "decide":
            rows = {lv: getattr(a, lv) for lv in LEVELS if getattr(a, lv)}
            if bool(rows) == a.as_session:
                raise ValueError("either the three levels or --as-session")
            print(decide(a.root, a.agent, rows, a.second_agent, a.user_said.strip(), a.assumed.strip(), a.asked, a.option))
            return 0
        path = a.root / ".workflow" / "meta.json"
        meta = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if a.cmd == "show":
            print(show(meta, a.level, a.agent, a.second))
            return 0
        got = chosen(meta)
        print("not asked yet: references/levels.md §Ask once" if not got else
              "assumed, ask when the user is there" if got.get("assumed") else
              "chosen for " + ", ".join(sorted(got["agents"])) if got.get("agents") else "as the session, by the user's choice")
        return 0 if got else 1
    except (OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
