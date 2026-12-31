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
from pathlib import Path

# Words that pick from what was shown, or agree with it: they name nothing by themselves.
REPLY = set("si sì ok okay va bene yes yep no sure fine the la il lo le un una prima seconda terza quarta primo secondo terzo quarto ultima ultimo first second third "
            "last one option opzione numero questa questo quella quello this that giusto perfetto accordo d procedi vai fai tu go ahead with con per me it as di".split())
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


def add_outside(p: argparse.ArgumentParser) -> None:
    p.add_argument("--outside", default="", metavar="WORDS",
                   help="the user answered with something that was not among the options: the words of theirs that name it, copied from --user-said")


def outside(words: str, said: str, offered: bool) -> str:
    """The user's own words for an answer nobody had shown them. ValueError when they do not name it."""
    words = " ".join(words.split())
    if offered:
        raise ValueError("--outside is for an answer that was not among the options, and this one was: leave it out")
    if words.lower() not in " ".join(said.split()).lower():
        raise ValueError(f"--outside {words!r} is not in --user-said: copy the user's words")
    if not set(re.findall(r"\w+", words.lower())) - REPLY:
        raise ValueError(f"--outside {words!r} agrees with something, it does not name it. {ASK}")
    return words


def own_words(source: str, said: str, root: Path) -> str:
    """Where the user wrote `said` before being asked: a link they can open, or a file that this reads. ValueError when it cannot
    stand in for the question."""
    source = source.strip()
    if len(said.split()) < 3:
        raise ValueError(f"{said!r} is a reply, not a sentence that answers by itself. Quote the whole sentence, or ask")
    if not re.match(r"https?://\S+$", source):
        root, file = root.resolve(), (root / source).resolve()
        mine = root / ".workflow" in file.parents and root / ".workflow" / "_source" not in file.parents   # PROJECT.md, PRD.md: the agent wrote them
        if not file.is_file() or root not in file.parents or mine:
            raise ValueError(f"--unprompted {source!r}: the link to the user's message, or a file of the project that holds their text, not one you wrote. "
                             "A message in a chat that has no link: copy it whole, as it is, into .workflow/_source/<date>-chat.md and pass that file. "
                             "An id alone is not enough: the user could not open it from the recap")
        if " ".join(said.split()) not in " ".join(file.read_text(encoding="utf-8", errors="replace").split()):
            raise ValueError(f"{source} does not contain these words. Copy the user's sentence as it is, or ask")
    return source


def shown(asked: str, options: list, chosen: str, keys: tuple, about: str | None = None, out: str = "", said: str = "") -> dict:
    """{"question", "options": [{"key", "label"}]} to keep in the record. ValueError when `chosen` was not offered.
    `out`: the words, inside `said`, that name an answer the options did not have (--outside).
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
    offered = chosen in {r["key"] for r in rows}
    if out:
        out = outside(out, said, offered)
    elif not offered:
        raise ValueError(f"{chosen!r} was not among the options shown ({', '.join(r['key'] for r in rows)}). {ASK}"
                         + (" If they wrote it themselves, add --outside with their words that name it." if said else ""))
    if about and not re.search(about, " ".join([text, *(r["label"] for r in rows)]), re.I):
        raise ValueError(f"neither the question nor its options name what is being recorded: these words answer something else. {ASK}")
    return {"question": text, "options": rows, **({"outside": out} if out else {})}


def on_card(card: str, line: str) -> dict:
    """{"question", "card"}: a question that stood with others in one card, with one answer for all. `line` is the point the answer is
    recorded for, `card` the whole text the user read. ValueError when the point was not there."""
    card, line = question(card), " ".join((line or "").split())
    if len(line.split()) < 3 or line not in card:
        raise ValueError(f"--line {line!r}: the point of the card that speaks of this, copied whole from --card. If the card did not have it, they were not asked. {ASK}")
    if line == card:
        raise ValueError("--card holds this question alone: record it with --asked and --option")
    return {"question": line, "card": card}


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
