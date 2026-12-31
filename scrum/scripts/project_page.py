#!/usr/bin/env python3
"""project_page.py — one page for the project: is it on time, the roadmap, what is going on now, the bugs, the sprints.

    project_page.py <root> [--lang it] [--out FILE]     read the tracker, write the page
    project_page.py <root> --data FILE                  the same from numbers already read, for an agent without a key
    project_page.py <root> --published URL              remember where the page was published, to update that one

The page is one HTML file that needs nothing else: published by an agent that can, opened from disk with any other
(`references/project-page.md`). The numbers come from the tracker's own history (sprint_history.py), the features from
`.workflow/tasks.md`, the versions, the reviews and the retrospectives from `.workflow/sprints.md` (project_state.py). A tracker that gives no history gets no burndown, and the page says so: nothing is estimated.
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
import issue_times  # noqa: E402
import meta_io  # noqa: E402
import project_state as state  # noqa: E402
import sprint_history as history  # noqa: E402

OUT = ".workflow/project-page.html"
TEMPLATE = Path(__file__).resolve().parent / "project_page.html"
WORDS = {
    "en": {
        "points": "points", "issues": "issues", "title": "{p}, project status",
        "late": "About {d} days late", "ahead_of": "About {d} days ahead", "on_time": "On time", "all_done": "All the planned work is done", "stops": "It stops at an answer",
        "rest_waits": "That counts only what can go on. The other {n} have no date: they wait for {w}.", "stuck_waits": "Nothing planned can go on: {n} issues have no date, because they wait for {w}.",
        "early": "Too early to say if it is on time", "no_plan": "No date to compare with", "empty": "Nothing is planned yet",
        "why": "{n} {u} are left in the planned sprints. At the pace of the last {k} closed sprints ({a} each) they end around {e}; the plan says {p}.",
        "why_one": "{n} {u} are left in the planned sprints. At the pace of the last closed sprint ({a}) they end around {e}; the plan says {p}.",
        "why_early": "{n} {u} are left in the planned sprints. A pace to compare them with exists once a sprint has been closed with something done.",
        "why_no_plan": "{n} {u} are left, and some of their sprints have no last day.", "unweighed": "{n} issues without an estimate are not counted.",
        "why_times": "{n} features are left in the planned sprints: about {t} at the times measured on the last {k}, pauses and answers included. They end around {e}; the last day is {p}.",
        "times": "Real times",
        "t_say": "How long an issue takes, from the first change to the merge. The time spent waiting for your answer is not work, and stands apart.",
        "t_average": "On average, over the last {k}: {a} of work and {b} waiting for you.",
        "t_few": "An average needs three measured issues: {k} so far.",
        "t_share": "Of all the time measured, {s}% was waiting for you.",
        "t_none": "No issue has been measured yet: the clock starts when one is marked in progress.",
        "t_measured": "measured",
        "t_work": "work",
        "t_answer": "waiting for you",
        "t_blocked": "blocked",
        "t_of": "{n} of {m}",
        "no_waits": "This tracker does not say how long an issue waited for an answer: that time is inside the work.",
        "left_out": "Not in the average, because the work ran out before the time did: {n}.",
        "roadmap": "Roadmap", "r_say": "The sprints in order, the features in each and how many of their issues are done. Open one to see its issues.",
        "past": "Earlier sprints", "later": "Later", "later_say": "Planned, in no sprint yet", "running_now": "now", "bugs_f": "Fixes", "other": "Other work",
        "nothing": "Nothing here yet.", "out": "out since {d}", "next": "next version", "planned_v": "planned", "stage": "Stage",
        "now": "Now", "wait_you": "Waiting for you", "doing": "In progress", "stuck": "Blocked", "nobody": "Nothing.", "waits": "Waits for: {w}", "no_reason": "No reason written.",
        "s_done": "done", "s_todo": "to do", "s_in_progress": "in progress", "s_in_review": "in review", "s_in_testing": "in testing", "s_blocked": "blocked", "secret": "A security problem",
        "unjudged": "A bug nobody has judged yet",
        "quality": "Quality", "open_bugs": "Open bugs by severity", "S1": "very serious", "S2": "serious", "S3": "medium", "S4": "small", "to_judge": "{n} still to be judged.", "secrets": "{n} of the open ones are about security: details only in the tracker.",
        "no_bugs": "None is open.", "release": "Is {v} ready?", "no_version": "No next version is written in the plan.",
        "c_planned": "Planned work", "c_bugs": "Bugs that stop a release", "c_ci": "Automatic checks", "c_tests": "Tried by the tester",
        "c_yes": "all right", "c_no": "{n} to go", "c_no_bugs": "{n} open", "c_no_ci": "{n} not green", "c_none": "not checked", "r_all": "Every check is all right. It comes out only after your yes.", "r_some": "All right: {n} of 4. It comes out only after your yes.", "sample": "Example with invented data",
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
        "search": "A project's status page: whether it is on time, the roadmap by sprint and feature, what is in progress or blocked, open bugs, burndown, velocity, sprint reviews and retrospectives. A Scrum and project management dashboard to read, generated from the issue tracker."},
    "it": {
        "points": "punti", "issues": "issue", "title": "{p}, stato del progetto",
        "late": "In ritardo di circa {d} giorni", "ahead_of": "In anticipo di circa {d} giorni", "on_time": "In linea con il piano", "all_done": "Tutto il lavoro previsto è chiuso", "stops": "Si ferma in attesa di una risposta",
        "rest_waits": "Qui si conta solo quello che può andare avanti. Le altre {n} non hanno una data: aspettano {w}.", "stuck_waits": "Niente di previsto può andare avanti: {n} issue non hanno una data, perché aspettano {w}.",
        "early": "Presto per dire se siamo in linea", "no_plan": "Manca una data con cui confrontarsi", "empty": "Non c'è ancora niente in programma",
        "why": "Negli sprint previsti restano {n} {u}. Al ritmo degli ultimi {k} sprint chiusi ({a} a sprint) finiscono verso il {e}; il piano dice {p}.",
        "why_one": "Negli sprint previsti restano {n} {u}. Al ritmo dell'ultimo sprint chiuso ({a}) finiscono verso il {e}; il piano dice {p}.",
        "why_early": "Negli sprint previsti restano {n} {u}. Il ritmo con cui confrontarli c'è solo dopo il primo sprint chiuso con del lavoro finito.",
        "why_no_plan": "Restano {n} {u}, e alcuni dei loro sprint non hanno un ultimo giorno.", "unweighed": "Issue senza stima, non contate: {n}.",
        "why_times": "Negli sprint previsti restano {n} funzionalità: circa {t} ai tempi misurati sulle ultime {k}, pause e risposte comprese. Finiscono verso il {e}; l'ultimo giorno è il {p}.",
        "times": "Tempi veri",
        "t_say": "Quanto dura una issue, dalla prima modifica all'unione. Il tempo passato ad aspettare una tua risposta non è lavoro, e sta a parte.",
        "t_average": "In media, sulle ultime {k}: {a} di lavoro e {b} in attesa di te.",
        "t_few": "Per una media servono tre issue misurate: finora sono {k}.",
        "t_share": "Di tutto il tempo misurato, il {s}% è stato attesa di una tua risposta.",
        "t_none": "Nessuna issue è ancora misurata: il tempo parte quando una viene segnata in corso.",
        "t_measured": "misurate",
        "t_work": "lavoro",
        "t_answer": "in attesa di te",
        "t_blocked": "bloccate",
        "t_of": "{n} su {m}",
        "no_waits": "Questo tracker non dice quanto una issue ha aspettato una risposta: quel tempo è dentro il lavoro.",
        "left_out": "Fuori dalla media, perché il lavoro è finito prima del tempo: {n}.",
        "roadmap": "Roadmap", "r_say": "Gli sprint in ordine, le funzionalità di ognuno e quante delle loro issue sono chiuse. Aprine una per vedere le issue.",
        "past": "Sprint precedenti", "later": "Più avanti", "later_say": "Previsto, ancora in nessuno sprint", "running_now": "adesso", "bugs_f": "Correzioni", "other": "Altro lavoro",
        "nothing": "Ancora niente.", "out": "pubblicata il {d}", "next": "prossima versione", "planned_v": "prevista", "stage": "Tappa",
        "now": "Adesso", "wait_you": "Aspettano te", "doing": "In corso", "stuck": "Bloccate", "nobody": "Niente.", "waits": "Aspetta: {w}", "no_reason": "Il motivo non è scritto.",
        "s_done": "chiusa", "s_todo": "da fare", "s_in_progress": "in corso", "s_in_review": "in revisione", "s_in_testing": "in prova", "s_blocked": "bloccata", "secret": "Un problema di sicurezza",
        "unjudged": "Un bug ancora da valutare",
        "quality": "Qualità", "open_bugs": "Bug aperti per gravità", "S1": "gravissimi", "S2": "gravi", "S3": "medi", "S4": "piccoli", "to_judge": "Ancora da valutare: {n}.", "secrets": "Di quelli aperti, riguardano la sicurezza: {n}. I dettagli sono solo nel tracker.",
        "no_bugs": "Nessuno è aperto.", "release": "La {v} è pronta?", "no_version": "Nel piano non è scritta una prossima versione.",
        "c_planned": "Lavoro previsto", "c_bugs": "Bug che fermano la release", "c_ci": "Controlli automatici", "c_tests": "Prova del tester",
        "c_yes": "a posto", "c_no": "ne mancano {n}", "c_no_bugs": "aperti: {n}", "c_no_ci": "non verdi: {n}", "c_none": "non controllato", "r_all": "Tutti i controlli sono a posto. Esce solo dopo il tuo sì.", "r_some": "Controlli a posto: {n} su 4. Esce solo dopo il tuo sì.", "sample": "Esempio con dati inventati",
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
        "search": "La pagina di stato di un progetto: se è in linea, la roadmap per sprint e funzionalità, il lavoro in corso o bloccato, i bug aperti, burndown, velocity, revisioni e retrospettive. Un cruscotto Scrum e di project management da leggere, creato dal tracker delle issue."}}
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


def when(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    months = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec", "it": "gen feb mar apr mag giu lug ago set ott nov dic"}[lang]
    return f"{d.day} {months.split()[d.month - 1]}"


def issue_line(i: dict, w: dict, more: str = "") -> str:
    name = i["title"] or (w["secret"] if i["secret"] else w["unjudged"])
    link = f'<a href="{esc(i["url"])}">{esc(i["key"])}</a> ' if i["url"] and i["key"] else f"{esc(i['key'] or '')} "
    return f"<li>{link}{esc(name)}<small>{esc(more)}</small></li>"


def step_of(i: dict, w: dict) -> str:
    return w["s_done"] if i["state"] == "done" else w["s_blocked"] if i["blocked"] else w[f"s_{i['step']}"]


def roadmap(rows: list[dict], versions: list[dict], w: dict, lang: str, stops: list[dict] = ()) -> str:
    def sprint(s: dict) -> str:
        parts = []
        for name, held in s["features"].items():
            title = {"bugs": w["bugs_f"], "other": w["other"]}.get(name, name)
            done = sum(i["state"] == "done" for i in held)
            parts.append(f'<details class="feat"><summary><span>{esc(title)}</span><span class="bar"><i style="width:{100 * done / len(held):.0f}%"></i></span>'
                         f'<span class="n">{done}/{len(held)}</span></summary><ul class="list">'
                         + "".join(issue_line(i, w, step_of(i, w)) for i in held) + "</ul></details>")
        dates = f"{when(s['start'], lang)} – {when(s['end'], lang)}" if s["start"] and s["end"] else w["later_say"] if s["state"] == "later" else ""
        badge = f'<span class="now">{w["running_now"]}</span>' if s["state"] == "active" else ""
        return (f'<div class="sprint"><div><h3>{esc(s["name"] or w["later"])}</h3><p class="dim">{dates}</p>{badge}</div>'
                f'<div>{"".join(parts) or "<p class=dim>" + w["nothing"] + "</p>"}</div></div>')

    first = next((v["name"] for v in versions if not v["published"]), None)
    marks: dict[int, str] = {}
    for v in versions:
        said = w["out"].format(d=when(v["published"], lang)) if v["published"] else w["next"] if v["name"] == first else w["planned_v"]
        text = f" · {v['text']}" if v["text"] else ""
        at = max((n for n, s in enumerate(rows) if s["name"] and state.number_in(s["name"]) in v["sprints"]), default=len(rows) - 1)
        marks[at] = marks.get(at, "") + f'<p class="mark"><b>{esc(v["name"])}</b><span>{esc(said + text)}</span></p>'
    for stop in stops:   # the work waits there for the user's yes
        at = next((n for n, s in enumerate(rows) if s["name"] and state.number_in(s["name"]) == stop["after"]), None)
        if at is not None:
            marks[at] = marks.get(at, "") + f'<p class="mark"><b>{w["stage"]}</b><span>{esc(stop["text"])}</span></p>'
    drawn = [sprint(s) + marks.get(n, "") for n, s in enumerate(rows)]
    old = max(0, sum(s["state"] == "closed" for s in rows) - 2)   # the last two closed ones stay in sight
    past = f'<details><summary>{w["past"]}</summary>{"".join(drawn[:old])}</details>' if old else ""
    return f'<section id="roadmap"><h2>{w["roadmap"]}</h2><p>{w["r_say"]}</p>{past}{"".join(drawn[old:])}</section>'


def now_section(items: list[dict], w: dict) -> str:
    live = [i for i in items if i["state"] == "open"]
    stuck = [i for i in live if i["blocked"] and not i["confirm"]]
    columns = (("wait_you", [(i, w["waits"].format(w=i["waits"]) if i["waits"] else "") for i in live if i["confirm"]]),
               ("doing", [(i, step_of(i, w)) for i in live if i["step"] != "todo" and not i["blocked"] and not i["confirm"]]),
               ("stuck", [(i, "" if i["secret"] else w["waits"].format(w=i["waits"]) if i["waits"] else w["no_reason"]) for i in stuck]))
    return (f'<section id="now"><h2>{w["now"]}</h2><div class="three">' + "".join(
        f"<div><h3><b>{len(held)}</b>{w[name]}</h3>" + (f'<ul class="list">{"".join(issue_line(i, w, m) for i, m in held)}</ul>' if held else f'<p class="dim">{w["nobody"]}</p>')
        + "</div>" for name, held in columns) + "</div></section>")


def quality(items: list[dict], version: dict | None, found: dict | None, w: dict) -> str:
    bugs = [i for i in items if i["bug"] and i["state"] == "open"]
    count = {s: sum(i["severity"] == s for i in bugs) for s in ("S1", "S2", "S3", "S4")}
    say = [w["to_judge"].format(n=n) for n in [sum(i["unjudged"] for i in bugs)] if n] + \
          [w["secrets"].format(n=n) for n in [sum(i["secret"] for i in bugs)] if n]
    left = f'<div><h3>{w["open_bugs"]}</h3><div class="sev">' + "".join(f"<div><b>{n}</b><span>{w[s]}</span></div>" for s, n in count.items()) \
        + f'</div><p class="dim">{esc(" ".join(say) or ("" if bugs else w["no_bugs"]))}</p></div>'
    if version and found:
        rows = "".join(f"<li>{w['c_' + k]}<small>{w['c_none'] if c['ok'] is None else w['c_yes'] if c['ok'] else w.get('c_no_' + k, w['c_no']).format(n=c['n'])}</small></li>"
                       for k, c in found.items())
        good = sum(c["ok"] is True for c in found.values())
        right = f'<div><h3>{w["release"].format(v=esc(version["name"]))}</h3><ul class="list">{rows}</ul><p class="dim">{w["r_all"] if good == len(found) else w["r_some"].format(n=good)}</p></div>'
    else:
        right = f'<div><p class="dim">{w["no_version"]}</p></div>'
    return f'<section id="quality"><h2>{w["quality"]}</h2><div class="three">{left}{right}</div></section>'


def times_section(t: dict, w: dict, lang: str) -> str:
    long = lambda h: issue_times.lasts(h, lang)  # noqa: E731
    if not t["sprints"]:
        return f'<section id="times"><h2>{w["times"]}</h2><p>{w["t_none"]}</p></section>'
    said = [w["t_average"].format(k=t["measured"], a=long(t["average"]["work"]), b=long(t["average"]["answer"])) if t["average"]
            else w["t_few"].format(k=t["measured"])]
    total, answer = sum(map(issue_times.whole, t["sprints"])), sum(s["answer"] for s in t["sprints"])
    if answer and total:
        said.append(w["t_share"].format(s=round(100 * answer / total)))
    rows = [[re.split(r"\s+[—–-]\s+", s["name"])[0], w["t_of"].format(n=s["measured"], m=s["of"]), *(long(s[k]) for k in ("work", "answer", "blocked"))]
            for s in reversed(t["sprints"])]
    return (f'<section id="times"><h2>{w["times"]}</h2><p>{w["t_say"]}</p><p style="margin:14px 0 18px"><strong>{esc(" ".join(said))}</strong></p>'
            + table([w["sprint"], w["t_measured"], w["t_work"], w["t_answer"], w["t_blocked"]], rows) + "</section>")


def verdict(p: dict, unit: str, w: dict, lang: str) -> tuple[str, str]:
    n = lambda v: number(v, lang)  # noqa: E731
    code = p["code"]
    title = {"late": w["late"], "ahead": w["ahead_of"], "done": w["all_done"], "waits": w["stops"]}.get(code) or w[code]
    if "times" in p:
        say = w["why_times"].format(n=p["times"]["issues"], t=issue_times.lasts(p["times"]["hours"], lang), k=p["times"]["measured"],
                                    e=when(p["expected"], lang), p=when(p["planned"], lang))
    elif "average" in p:
        say = w["why" if p["over"] > 1 else "why_one"].format(n=n(p["left"]), u=unit, k=p["over"], a=n(p["average"]),
                                                                  e=when(p["expected"], lang), p=when(p["planned"], lang))
    else:
        say = w.get(f"why_{code}", "").format(n=n(p["left"]), u=unit)
    if p["unestimated"] and "times" not in p:
        say += " " + w["unweighed"].format(n=p["unestimated"])
    if p.get("waits"):
        say = " ".join([*([say] if say else []), w["rest_waits" if say else "stuck_waits"].format(n=p["held"], w=state.named(p["waits"], lang))])
    return title.format(d=p.get("days")), say


def render(project: str, provider: str, repo: str | None, data: dict, sprints_md: str, today: date, lang: str,
           sample: bool = False, more: dict | None = None) -> str:
    """`more` is what `gather` found: rows, items, versions, pace, checks. Without it the page has the sprints alone."""
    w = WORDS[lang]
    n = lambda v: number(v, lang)  # noqa: E731
    unit, sprints = w[data["unit"]], data["sprints"]
    active = next((s for s in reversed(sprints) if s["state"] == "active"), None)
    shown = active or (sprints[-1] if sprints else None)
    closed = [s for s in sprints if s["state"] == "closed"]
    recent, small = history.usual(sprints)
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

    top, reason, sections, links = finding, say, {"roadmap": "", "now": "", "quality": "", "times": ""}, []
    if more:
        top, reason = verdict(more["pace"], unit, w, lang)
        burn = f"<h2>{esc(finding)}</h2><p>{esc(say)}</p>" + burn
        following = next((v for v in more["versions"] if not v["published"]), None)
        sections = {"roadmap": roadmap(more["rows"], more["versions"], w, lang, more.get("stages") or []), "now": now_section(more["items"], w),
                    "quality": quality(more["items"], following, more["checks"], w), "times": times_section(more["times"], w, lang)}
        links = [(k, w[k]) for k in ("roadmap", "now", "quality", "times")]
    links += [("velocity", w["velocity"])] * bool(sprints) + [("reports", w["reports"])]
    nav = '<nav class="in">' + "".join(f'<a href="#{k}">{t}</a>' for k, t in links) + "</nav>"

    velocity = ""
    if sprints:
        rows = [[s["name"] + (f" ({w['running']})" if s["state"] == "active" else ""), n(s["committed"]), n(s["done"]), n(s["carried"])]
                for s in reversed(sprints)]
        velocity = (f'<section id="velocity"><h2>{w["velocity"]}</h2><p>{w["v_say" if average is not None else "v_say_first"].format(u=unit)}{" " + esc(w["left_out"].format(n=", ".join(map(label, small)))) if small else ""}</p>'
                    f'<div class="key"><span><i style="background:var(--plan)"></i>{w["committed"]}</span>'
                    f'<span><i style="background:var(--done)"></i>{w["done"]}</span></div>'
                    f'<figure><svg id="velo" role="img" tabindex="0" aria-label="{w["velocity"]}"></svg><div class="tip" hidden></div></figure>'
                    f'<details><summary>{w["numbers"]}</summary>'
                    + table([w["sprint"], w["committed"], w["done"], w["carried"]], rows) + "</details></section>")

    parts = []
    for i, r in enumerate(reports(sprints_md)):
        sides = "".join(f"<div><h3>{w[k]}</h3>{prose(r[k], repo) or '<p class=dim>' + w['missing'] + '</p>'}</div>" for k in ("review", "retro"))
        parts.append(f"<details{'' if i else ' open'}><summary>{esc(r['name'])}</summary><div class=two>{sides}</div></details>")
    told = f'<section id="reports"><h2>{w["reports"]}</h2>' + ("".join(parts) or f'<p>{w["no_reports"]}</p>') + "</section>"

    notes = [w["sample"] + "."] if sample else \
        [w["updated"].format(d=today.strftime("%d/%m/%Y") if lang == "it" else today.isoformat(), t=NAMES.get(provider, provider))]
    notes += [w[x["code"]].format(n=", ".join(x.get("names", []))) for x in data.get("notes", []) if x.get("code") in w]
    page = {"lang": lang, "t": {k: w[k] for k in ("left", "steady", "added", "begin", "done", "committed", "carried")},
            "average": average,
            "burn": {**{k: shown[k] for k in ("start", "end", "committed", "days")}, "length": length} if shown and shown["days"] else None,
            "velocity": [{**{k: s[k] for k in ("name", "committed", "done", "carried")}, "short": short(s["name"], i + 1)} for i, s in enumerate(sprints)]}
    fill = {"lang": lang, "title": esc(w["title"].format(p=project)), "search": esc(w["search"]), "project": esc(project),
            "sample": f'<p class="sample">{w["sample"]}</p>' if sample else "", "finding": esc(top), "say": esc(reason) + "".join(f'</p><p class="say"><b>{esc(a)}</b>' for a in (more or {}).get("alerts") or []), "nav": nav, **sections,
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
    for i in data.get("items", []):
        if not isinstance(i, dict) or i.get("state") not in ("open", "done", "dropped") or not {"key", "title"} <= set(i) \
                or i.setdefault("step", "todo") not in ("todo", "in_progress", "in_review", "in_testing"):
            raise ValueError("each item needs key, title, state (open, done, dropped) and step (todo, in_progress, in_review, in_testing)")
        i.setdefault("sprint", None), i.setdefault("points", None), i.setdefault("labels", [])
        if i.setdefault("time", None):
            datetime.fromisoformat(i["time"]["start"]), i["time"]["end"] and datetime.fromisoformat(i["time"]["end"])
            i["time"].update({k: float(i["time"][k]) for k in ("work", "answer", "blocked")})
    if "items" in data:
        data.setdefault("calendar", [{k: s[k] for k in ("name", "start", "end", "state")} for s in data["sprints"]])
        for s in data["calendar"]:
            for key in ("start", "end"):
                if s.setdefault(key, None):
                    date.fromisoformat(s[key])
    return data


def gather(root: Path, meta: dict, data: dict, sprints_md: str, now: datetime, repo: str | None, call=None) -> dict | None:
    """The roadmap, the present and the bugs, when the tracker's issues were read."""
    if "items" not in data:
        return None
    tasks = root / ".workflow" / "tasks.md"
    told = state.features(tasks.read_text(encoding="utf-8") if tasks.is_file() else "", (meta.get("tracker") or {}).get("issue_map") or {})
    items = state.described(data["items"], meta.get("scrum") or {}, data.get("waits") or {})
    rows = state.roadmap(items, [i["key"] for i in data["items"]], told, data["calendar"])
    versions = state.versions(sprints_md, data["published"] if "published" in data else state.published(root, repo, call))
    following = next((v for v in versions if not v["published"]), None)
    held = data.get("held") or {}
    for raw, i in zip(data["items"], items):
        i["held"] = held.get(raw["key"])
    waits = state.answers(items, [i for i in items if i["held"] and i["state"] == "open" and i["sprint"]])
    times = state.times(items, data["sprints"], now)
    return {"items": items, "rows": rows, "versions": versions, "times": times, "stages": state.stages(sprints_md), "alerts": state.forecast_alerts(sprints_md),
            "pace": state.pace(items, data["calendar"], data["sprints"], data["unit"], now.date(), times["forecast"], waits),
            "checks": (data.get("checks") or state.checks(root, following, rows, repo, call)) if following else None}


def read(provider: str, project: dict, scrum: dict, now: datetime) -> dict:
    env, states = os.environ.get, scrum.get("states") or {}
    review = states.get("in_review") or "In Review"
    if provider == "github":
        import flow
        try:
            board = flow.Board(project["repo"])
            out = history.github(board, scrum.get("cadence_weeks") or 2, now, states.get("blocked_label") or "blocked")
            label = states.get("blocked_label") or "blocked"
            blocked = flow.recheck(board, label, False, now.date().isoformat())
            planned = [int(i["key"][1:]) for i in out["items"] if i["state"] == "open" and i["sprint"]]
            return {**out, "waits": {x["issue"]: x["waits_for"] for rows in blocked.values() for x in rows},
                    "held": {f"#{n}": f"#{on}" for n, on in flow.held(board, planned, label).items()}}
        except RuntimeError as e:
            raise history.NoHistory(str(e)) from None
    if provider == "linear":
        import linear_setup
        key = env("LINEAR_API_KEY")
        if not key:
            raise LookupError("set LINEAR_API_KEY in the environment, or pass --data")
        try:
            return history.linear(lambda q, v: linear_setup.call(q, v, key), project["team_id"], now, project.get("project_id"), review)
        except linear_setup.LinearError as e:
            raise history.NoHistory(str(e)) from None
    import jira_setup
    from jira_estimate import allowed_base
    if not env("JIRA_EMAIL") or not env("JIRA_API_TOKEN"):
        raise LookupError("set JIRA_EMAIL and JIRA_API_TOKEN in the environment, or pass --data")
    base = allowed_base(project["site"])
    client = jira_setup.Jira(base, env("JIRA_EMAIL"), env("JIRA_API_TOKEN"))

    def ask(method: str, path: str, body: dict | None = None):
        try:
            status, got = client.call(method, path, body, lists=True)
        except jira_setup.JiraError as e:
            raise history.NoHistory(str(e)) from None
        if status != 200:
            raise history.NoHistory(f"Jira answered {status} to {path.split('?')[0]}")
        return got
    return history.jira(lambda p: ask("GET", p), lambda p, b: ask("POST", p, b), project["project_key"],
                        str(project["board_id"]), now, base, review)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--lang", choices=sorted(WORDS), default="en")
    ap.add_argument("--out", type=Path, help=f"default: <root>/{OUT}")
    ap.add_argument("--repo", help="Linear, Jira: OWNER/NAME where the code is, for the releases and the checks")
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
            read(provider, project, meta.get("scrum") or {}, now)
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
    sprints_md = md.read_text(encoding="utf-8") if md.is_file() else ""
    code = project.get("repo") if provider == "github" else a.repo
    call = None
    if code and not a.data:
        import flow
        call = flow.gh_api
    more = gather(a.root, meta, data, sprints_md, now, code, call)
    page = render(meta.get("project_name") or meta.get("project_slug") or a.root.resolve().name, provider,
                  project.get("repo") if provider == "github" else None, data,
                  sprints_md, now.date(), a.lang, a.sample, more)
    out = a.out or a.root / OUT
    meta_io.write_text(out, page)
    print(json.dumps({"page": str(out), "published_at": (meta.get("scrum") or {}).get("page_url"),
                      "on_time": more and more["pace"], "times": more and more["times"], "next_version": more and more["checks"], "sprints": len(data["sprints"]), "without_burndown": [s["name"] for s in data["sprints"] if not s["days"]],
                      "notes": data.get("notes", [])}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
