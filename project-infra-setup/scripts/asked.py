"""asked.py — what the user was shown when they chose: the question and its options, kept beside their words.

Their words alone prove nothing: "va bene" answers whatever was asked last. On a real project (2026-12-30) `free` was
recorded for Git with the answer to a card about GitHub and Vercel, and nobody had ever proposed git-flow.

A script cannot see the conversation. It refuses a choice that was not among the options declared, and it leaves the
question in the project, where the user can say "you never asked me this". Declaring a question that was not asked is
still possible: it is now a false record, not an oversight.
"""
from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone

ASK = "Ask the user that question with its options, then record it."


def add_arguments(p: argparse.ArgumentParser, keys: tuple) -> None:
    p.add_argument("--asked", default="", metavar="QUESTION", help="the question, as the user read it")
    p.add_argument("--option", action="append", default=[], metavar="KEY=LABEL",
                   help=f"once for each option shown, as the user read it; KEY is one of {', '.join(keys)}")


def question(asked: str) -> str:
    """The question on one line. ValueError when there is none."""
    text = " ".join((asked or "").split())
    if not text:
        raise ValueError(f"--asked is missing: the question these words answer, as the user read it. {ASK}")
    return text


def shown(asked: str, options: list, chosen: str, keys: tuple, about: str | None = None) -> dict:
    """{"question", "options": [{"key", "label"}]} to keep in the record. ValueError when `chosen` was not offered.
    `about`: a pattern that the question or a label must contain, for a choice that has a name of its own."""
    text, rows = question(asked), []
    for o in options or []:
        key, eq, label = o.partition("=")
        key, label = key.strip(), " ".join(label.split())
        if not eq or key not in keys or not label:
            raise ValueError(f"--option {o!r}: write KEY=\"the option as the user read it\", KEY one of {', '.join(keys)}")
        rows.append({"key": key, "label": label})
    if len({r["key"] for r in rows}) < 2:
        raise ValueError(f"--option: at least two different answers, of {', '.join(keys)}. With one the user was told, not asked. {ASK}")
    if chosen not in {r["key"] for r in rows}:
        raise ValueError(f"{chosen!r} was not among the options shown ({', '.join(r['key'] for r in rows)}). {ASK}")
    if about and not re.search(about, " ".join([text, *(r["label"] for r in rows)]), re.I):
        raise ValueError(f"neither the question nor its options name what is being recorded: these words answer something else. {ASK}")
    return {"question": text, "options": rows}


def add_when(p: argparse.ArgumentParser) -> None:
    p.add_argument("--decided-at", default="", metavar="ISO", help="when the user answered, if it was not now: 2026-12-28 or 2026-12-28T15:04:00Z")


def when(given: str, old: object, new: dict, now: str) -> str:
    """The moment of the answer. `given` when it is known; the one already recorded when the same answer, in the same words, is
    recorded again; otherwise `now`. ValueError when `given` is not a past date."""
    if given := (given or "").strip():
        try:
            at = datetime.fromisoformat(given.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"--decided-at {given!r}: write 2026-12-28 or 2026-12-28T15:04:00Z") from None
        if (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) > datetime.now(timezone.utc):
            raise ValueError(f"--decided-at {given!r} is in the future")
        return given
    same = isinstance(old, dict) and new.get("user_said") and all(old.get(k) == v for k, v in new.items())
    return str(old.get("decided_at") or now) if same else now
