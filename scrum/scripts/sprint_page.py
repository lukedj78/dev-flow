#!/usr/bin/env python3
"""sprint_page.py — one page for the project: the current sprint's burndown, the velocity, the reviews and retrospectives.

    sprint_page.py <root> [--lang it] [--out FILE]     read the tracker, write the page
    sprint_page.py <root> --data FILE                  the same from numbers already read, for an agent without a key
    sprint_page.py <root> --published URL              remember where the page was published, to update that one

The page is one HTML file that needs nothing else: published by an agent that can, opened from disk with any other
(`references/sprint-page.md`). The numbers come from the tracker's own history (sprint_history.py), the reports from
`.workflow/sprints.md`. A tracker that gives no history gets no burndown, and the page says so: nothing is estimated.
GitHub: `gh` logged in. Linear: LINEAR_API_KEY. Jira: JIRA_EMAIL and JIRA_API_TOKEN. From the environment only, never
printed, never in the page. Reads the tracker, never writes to it. Stdlib only.
Exit 0 written, 1 the tracker refused, 2 missing input.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import sprint_history as history  # noqa: E402

OUT = ".workflow/sprint-page.html"
TEMPLATE = Path(__file__).resolve().parent / "sprint_page.html"
WORDS = {
    "en": {
        "points": "points", "issues": "issues", "title": "{p} sprints", "sample": "Example with invented data",
        "active": "{s}: {n} {u} to go, {d} days left", "last_day": "{s}: {n} {u} to go on the last day",
        "overdue": "{s}: {n} {u} still open past its last day",
        "finished": "{s}: everything is done", "none": "No sprint is running", "no_sprints": "No sprint has started yet",
        "behind": "At a steady pace there would be {n} fewer.", "ahead": "It is {n} ahead of a steady pace.",
        "in_line": "It is in line with a steady pace.", "last_was": "Below, how {s} went.",
        "left": "left", "steady": "steady pace", "added": "added", "begin": "start", "day": "Day", "scope": "in the sprint",
        "done": "done", "committed": "planned", "carried": "carried over", "f_done": "Done", "of": "of {n} planned",
        "f_added": "Added during the sprint", "f_removed": "Taken out during the sprint", "f_average": "Usual velocity",
        "per_sprint": "a sprint, last {n} closed", "f_blocked": "Without an estimate", "not_drawn": "not in the chart",
        "velocity": "Velocity", "v_say": "What each sprint planned and what it finished, in {u}. The dashed line is the average of the last closed ones.",
        "v_say_first": "What each sprint planned and what it finished, in {u}.",
        "numbers": "The numbers", "sprint": "Sprint", "reports": "Reviews and retrospectives", "review": "Review",
        "retro": "Retrospective", "no_reports": "None yet: the first ones come when a sprint is closed.", "missing": "Not written.",
        "no_burndown": "No burndown here: the tracker was read without its day by day history, and it is not made up.",
        "updated": "Updated on {d}, from {t}. Days are in UTC.", "running": "running",
        "renamed": "These sprints were renamed, so the days before the change may count less work than there was: {n}.",
        "cut": "The tracker's history is longer than what was read: closed sprints have totals that may be low, and no daily line.",
        "whole_team": "Linear counts the whole team's cycle, so work on the team's other projects is included.",
        "search": "A project's sprint page: burndown chart of the current sprint, velocity of the past ones, and the sprint reviews and retrospectives. A Scrum dashboard to read, generated from the issue tracker."},
    "it": {
        "points": "punti", "issues": "issue", "title": "Sprint di {p}", "sample": "Esempio con dati inventati",
        "active": "{s}: {n} {u} da chiudere in {d} giorni", "last_day": "{s}: {n} {u} da chiudere, ultimo giorno",
        "overdue": "{s}: {n} {u} ancora aperti dopo l'ultimo giorno",
        "finished": "{s}: è tutto chiuso", "none": "Nessuno sprint in corso", "no_sprints": "Nessuno sprint è ancora iniziato",
        "behind": "A ritmo costante ne resterebbero {n} in meno.", "ahead": "È in anticipo di {n} rispetto a un ritmo costante.",
        "in_line": "È in linea con un ritmo costante.", "last_was": "Qui sotto, com'è andato {s}.",
        "left": "da chiudere", "steady": "ritmo costante", "added": "aggiunti", "begin": "inizio", "day": "Giorno", "scope": "nello sprint",
        "done": "chiusi", "committed": "previsti", "carried": "rimandati", "f_done": "Chiusi", "of": "su {n} previsti",
        "f_added": "Aggiunti a sprint iniziato", "f_removed": "Tolti a sprint iniziato", "f_average": "Velocity abituale",
        "per_sprint": "a sprint, ultimi {n} chiusi", "f_blocked": "Senza stima", "not_drawn": "non sono nel grafico",
        "velocity": "Velocity", "v_say": "Quanto ogni sprint aveva previsto e quanto ha chiuso, in {u}. La linea tratteggiata è la media degli ultimi chiusi.",
        "v_say_first": "Quanto ogni sprint aveva previsto e quanto ha chiuso, in {u}.",
        "numbers": "I numeri", "sprint": "Sprint", "reports": "Revisioni e retrospettive", "review": "Revisione",
        "retro": "Retrospettiva", "no_reports": "Ancora nessuna: le prime arrivano quando si chiude uno sprint.", "missing": "Non è stata scritta.",
        "no_burndown": "Qui il burndown manca: il tracker è stato letto senza la storia giorno per giorno, e non viene inventata.",
        "updated": "Aggiornata il {d}, da {t}. I giorni sono in UTC.", "running": "in corso",
        "renamed": "Questi sprint hanno cambiato nome, quindi i giorni prima del cambio possono contare meno lavoro di quello che c'era: {n}.",
        "cut": "La storia del tracker è più lunga di quella letta: gli sprint chiusi hanno totali che possono essere bassi, e nessuna linea giornaliera.",
        "whole_team": "Linear conta il ciclo di tutto il team, quindi c'è anche il lavoro sugli altri progetti del team.",
        "search": "La pagina degli sprint di un progetto: grafico burndown dello sprint in corso, velocity di quelli passati, revisioni e retrospettive. Un cruscotto Scrum da leggere, creato dal tracker delle issue."}}
NAMES = {"github": "GitHub", "linear": "Linear", "jira": "Jira"}
REVIEW, RETRO = re.compile(r"^(?:review|revisione)\b", re.I), re.compile(r"^(?:retrospective|retrospettiva)\b", re.I)
esc = html.escape


def reports(text: str) -> list[dict]:
    """The sprints of sprints.md that have a review or a retrospective, the newest first."""
    out: list[dict] = []
    current = part = None
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        h = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line)
        if h and len(h.group(1)) <= 2:
            current, part = {"name": h.group(2), "review": [], "retro": []}, None
            out.append(current)
        elif h:
            part = "review" if REVIEW.match(h.group(2)) else "retro" if RETRO.match(h.group(2)) else None
        elif current and part:
            current[part].append(line)
    out = [r for r in out if any(s.strip() for s in r["review"] + r["retro"])]
    return sorted(out, key=lambda r: int(short(r["name"], 0)), reverse=True)


def inline(text: str, repo: str | None) -> str:
    """Bold, code, https links and, on GitHub, issue numbers. Everything else is text."""
    out, at = [], 0
    for m in re.finditer(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\((https://[^\s)]+)\)|(?<![\w/&])#(\d+)\b", text):
        out.append(esc(text[at:m.start()]))
        bold, code, label, url, n = m.groups()
        if bold or code:
            out.append(f"<strong>{esc(bold)}</strong>" if bold else f"<code>{esc(code)}</code>")
        elif url:
            out.append(f'<a href="{esc(url)}">{esc(label)}</a>')
        else:
            out.append(f'<a href="https://github.com/{esc(repo)}/issues/{n}">#{n}</a>' if repo else f"#{n}")
        at = m.end()
    return "".join(out) + esc(text[at:])


def prose(lines: list[str], repo: str | None) -> str:
    blocks: list[list[str]] = []   # [tag, text]
    for line in lines:
        item = re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)$", line)
        if item:
            blocks.append(["li", item.group(1)])
        elif not line.strip():
            blocks.append(["", ""])
        elif blocks and blocks[-1][0] == "li" and line[0].isspace():
            blocks[-1][1] += " " + line.strip()
        else:
            blocks.append(["p", line.strip()])
    out = "".join(f"<{t}>{inline(s, repo)}</{t}>" for t, s in blocks if t)
    return re.sub(r"(?:<li>.*?</li>)+", lambda m: f"<ul>{m.group()}</ul>", out)


def number(value: float, lang: str) -> str:
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if lang == "it" else text


def short(name: str, position: int) -> str:
    m = re.search(r"\d+", name)
    return m.group() if m else str(position)


def table(head: list[str], rows: list[list[str]]) -> str:
    return ("<table><thead><tr>" + "".join(f"<th>{esc(h)}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>")


def render(project: str, provider: str, repo: str | None, data: dict, sprints_md: str, today: date, lang: str,
           sample: bool = False) -> str:
    w = WORDS[lang]
    n = lambda v: number(v, lang)  # noqa: E731
    unit, sprints = w[data["unit"]], data["sprints"]
    active = next((s for s in reversed(sprints) if s["state"] == "active"), None)
    shown = active or (sprints[-1] if sprints else None)
    closed = [s for s in sprints if s["state"] == "closed"]
    recent = closed[-3:]
    average = sum(s["done"] for s in recent) / len(recent) if recent else None
    label = lambda s: re.split(r"\s+[—–-]\s+", s["name"])[0]  # noqa: E731

    burn, figures, say = "", "", ""
    if not shown:
        finding = w["no_sprints"]
    else:
        length = (date.fromisoformat(shown["end"]) - date.fromisoformat(shown["start"])).days + 1
        days = shown["days"]
        left = days[-1]["left"] if days else max(0, shown["committed"] - shown["done"])
        remaining = (date.fromisoformat(shown["end"]) - today).days
        if not active:
            finding, say = w["none"], w["last_was"].format(s=shown["name"])
        elif left == 0 and shown["done"]:
            finding, say = w["finished"].format(s=label(shown)), shown["name"]
        else:
            key = "active" if remaining > 0 else "last_day" if remaining == 0 else "overdue"
            finding = w[key].format(s=label(shown), n=n(left), u=unit, d=remaining)
            if days and remaining >= 0:
                gap = left - shown["committed"] * (1 - len(days) / length)
                near = abs(gap) <= max(1, shown["committed"] * .1)
                say = w["in_line"] if near else w["behind" if gap > 0 else "ahead"].format(n=n(round(abs(gap)) or 1))
        if days:
            rows = [[w["begin"], n(shown["committed"]), n(shown["committed"])]] + [[d["date"], n(d["left"]), n(d["scope"])] for d in days]
            burn = (f'<figure><svg id="burn" role="img" tabindex="0" aria-label="Burndown: {esc(finding)}"></svg>'
                    f'<div class="tip" hidden></div></figure><details><summary>{w["numbers"]}</summary>'
                    + table([w["day"], w["left"], w["scope"]], rows) + "</details>")
        else:
            burn = f'<p style="margin-top:22px">{w["no_burndown"]}</p>'
        moved = days[-1]["scope"] - shown["committed"] if days else 0
        cells = [(w["f_done"], n(shown["done"]), w["of"].format(n=n(shown["committed"])))]
        if moved:
            cells.append((w["f_added" if moved > 0 else "f_removed"], n(abs(moved)), unit))
        if average is not None:
            cells.append((w["f_average"], n(average), w["per_sprint"].format(n=len(recent))))
        if shown["unestimated"] and data["unit"] == "points":
            cells.append((w["f_blocked"], f"{shown['unestimated']} issue", w["not_drawn"]))
        figures = "<dl>" + "".join(f"<div><dt>{a}</dt><dd>{b}<small>{c}</small></dd></div>" for a, b, c in cells) + "</dl>"

    velocity = ""
    if sprints:
        rows = [[s["name"] + (f" ({w['running']})" if s["state"] == "active" else ""), n(s["committed"]), n(s["done"]), n(s["carried"])]
                for s in reversed(sprints)]
        velocity = (f'<section><h2>{w["velocity"]}</h2><p>{w["v_say" if average is not None else "v_say_first"].format(u=unit)}</p>'
                    f'<div class="key"><span><i style="background:var(--plan)"></i>{w["committed"]}</span>'
                    f'<span><i style="background:var(--done)"></i>{w["done"]}</span></div>'
                    f'<figure><svg id="velo" role="img" tabindex="0" aria-label="{w["velocity"]}"></svg><div class="tip" hidden></div></figure>'
                    f'<details><summary>{w["numbers"]}</summary>'
                    + table([w["sprint"], w["committed"], w["done"], w["carried"]], rows) + "</details></section>")

    parts = []
    for i, r in enumerate(reports(sprints_md)):
        sides = "".join(f"<div><h3>{w[k]}</h3>{prose(r[k], repo) or '<p class=dim>' + w['missing'] + '</p>'}</div>" for k in ("review", "retro"))
        parts.append(f"<details{'' if i else ' open'}><summary>{esc(r['name'])}</summary><div class=two>{sides}</div></details>")
    told = f'<section><h2>{w["reports"]}</h2>' + ("".join(parts) or f'<p>{w["no_reports"]}</p>') + "</section>"

    notes = [w["sample"] + "."] if sample else \
        [w["updated"].format(d=today.strftime("%d/%m/%Y") if lang == "it" else today.isoformat(), t=NAMES.get(provider, provider))]
    notes += [w[x["code"]].format(n=", ".join(x.get("names", []))) for x in data.get("notes", []) if x.get("code") in w]
    page = {"lang": lang, "t": {k: w[k] for k in ("left", "steady", "added", "begin", "done", "committed", "carried")},
            "average": average,
            "burn": {**{k: shown[k] for k in ("start", "end", "committed", "days")}, "length": length} if shown and shown["days"] else None,
            "velocity": [{**{k: s[k] for k in ("name", "committed", "done", "carried")}, "short": short(s["name"], i + 1)} for i, s in enumerate(sprints)]}
    fill = {"lang": lang, "title": esc(w["title"].format(p=project)), "search": esc(w["search"]), "project": esc(project),
            "sample": f'<p class="sample">{w["sample"]}</p>' if sample else "", "finding": esc(finding), "say": esc(say),
            "burndown": burn, "figures": figures, "velocity": velocity, "reports": told,
            "footer": "".join(f"<p>{esc(x)}</p>" for x in notes),
            "data": json.dumps(page, ensure_ascii=False).replace("<", "\\u003c")}
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m.group(1)], TEMPLATE.read_text(encoding="utf-8"))


def checked(data: dict) -> dict:
    """Numbers an agent wrote by hand: refuse what the page could not draw truthfully."""
    if data.get("unit") not in ("points", "issues") or not isinstance(data.get("sprints"), list):
        raise ValueError('needs {"unit": "points" or "issues", "sprints": [...]}')
    for s in data["sprints"]:
        for key in ("name", "start", "end", "state", "committed", "done"):
            if key not in s:
                raise ValueError(f"sprint {s.get('name')!r} has no {key}")
        date.fromisoformat(s["start"]), date.fromisoformat(s["end"])
        s.setdefault("carried", 0), s.setdefault("unestimated", 0), s.setdefault("days", [])
        for d in s["days"]:
            date.fromisoformat(d["date"]), float(d["left"]), float(d["scope"])
    return data


def read(provider: str, project: dict, weeks: int, now: datetime) -> dict:
    env = os.environ.get
    if provider == "github":
        import flow
        try:
            return history.github(flow.Board(project["repo"]), weeks, now)
        except RuntimeError as e:
            raise history.NoHistory(str(e)) from None
    if provider == "linear":
        import linear_setup
        key = env("LINEAR_API_KEY")
        if not key:
            raise LookupError("set LINEAR_API_KEY in the environment, or pass --data")
        try:
            return history.linear(lambda q, v: linear_setup.call(q, v, key), project["team_id"], now)
        except linear_setup.LinearError as e:
            raise history.NoHistory(str(e)) from None
    import jira_setup
    from jira_estimate import allowed_base
    if not env("JIRA_EMAIL") or not env("JIRA_API_TOKEN"):
        raise LookupError("set JIRA_EMAIL and JIRA_API_TOKEN in the environment, or pass --data")
    client = jira_setup.Jira(allowed_base(project["site"]), env("JIRA_EMAIL"), env("JIRA_API_TOKEN"))

    def ask(method: str, path: str, body: dict | None = None):
        try:
            status, got = client.call(method, path, body, lists=True)
        except jira_setup.JiraError as e:
            raise history.NoHistory(str(e)) from None
        if status != 200:
            raise history.NoHistory(f"Jira answered {status} to {path.split('?')[0]}")
        return got
    return history.jira(lambda p: ask("GET", p), lambda p, b: ask("POST", p, b), project["project_key"],
                        str(project["board_id"]), now)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--lang", choices=sorted(WORDS), default="en")
    ap.add_argument("--out", type=Path, help=f"default: <root>/{OUT}")
    ap.add_argument("--data", type=Path, help="the numbers as JSON, instead of reading the tracker")
    ap.add_argument("--sample", action="store_true", help="say on the page that the data is invented")
    ap.add_argument("--published", metavar="URL", help="only record the address in meta.json#scrum.page_url")
    a = ap.parse_args(argv)
    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"{path} is not there: is this a dev-flow project?", file=sys.stderr)
        return 2
    if a.published:
        if not re.fullmatch(r"https://[^\s\"'<>]+", a.published):
            print("--published takes an https address", file=sys.stderr)
            return 2
        with meta_io.locked(path.parent):
            meta = meta_io.load_or_exit(path)
            meta.setdefault("scrum", {})["page_url"] = a.published
            meta_io.write_json(path, meta)
        print(f"recorded: {a.published}")
        return 0
    meta = meta_io.load_or_exit(path)
    tracker, now = meta.get("tracker") or {}, datetime.now(timezone.utc)
    provider, project = tracker.get("provider"), tracker.get("project") or {}
    if provider not in NAMES:
        print("no tracker chosen in meta.json#tracker.provider", file=sys.stderr)
        return 2
    try:
        data = checked(json.loads(a.data.read_text(encoding="utf-8"))) if a.data else \
            read(provider, project, (meta.get("scrum") or {}).get("cadence_weeks") or 2, now)
    except history.NoHistory as e:
        print(e, file=sys.stderr)
        return 1
    except KeyError as e:
        print(f"meta.json#tracker.project has no {e.args[0]}", file=sys.stderr)
        return 2
    except (LookupError, ValueError, TypeError, OSError) as e:
        print(e, file=sys.stderr)
        return 2
    md = a.root / ".workflow" / "sprints.md"
    page = render(meta.get("project_name") or meta.get("project_slug") or a.root.resolve().name, provider,
                  project.get("repo") if provider == "github" else None, data,
                  md.read_text(encoding="utf-8") if md.is_file() else "", now.date(), a.lang, a.sample)
    out = a.out or a.root / OUT
    meta_io.write_text(out, page)
    print(json.dumps({"page": str(out), "published_at": (meta.get("scrum") or {}).get("page_url"),
                      "sprints": len(data["sprints"]), "without_burndown": [s["name"] for s in data["sprints"] if not s["days"]],
                      "notes": data.get("notes", [])}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
