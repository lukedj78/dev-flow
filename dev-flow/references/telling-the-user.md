# Telling the user — nothing is left hanging in silence

The user's rule (2026-12-31), for every project and every skill: **they always know what is being done and what waits for them.** It came from a pull
request that was ready at 14:47 and was mentioned at 15:28, only because they asked. The reason, in their words: «se tu fai le cose in silenzio, aspetti me […]
io poi magari mi dimentico e non guardo». This file is the only place where the rule is written in full; the others point here.

## When to speak

| Moment | What to say |
|---|---|
| Work of more than a few minutes begins | what you are about to do, and what they will get at the end. One or two lines, before the first step |
| Something becomes ready for them | **at once**: the link, and the one thing to do («Premi Merge», «Rispondi sì o no: …»). Not with the next summary |
| The work stops, or a check stays red and you cannot settle it | at once: why, and what would start it again |
| The work changes direction | at once: what changes, and why |
| The turn ends | what is finished, what is still running, what waits for them. Only the lines that have something in them; when nothing is left, say that |

"Waits for them" is a merge, an answer, an approval, a key, an account, a trial by eye. A question asked only in a file, in a pull request or on an issue has not
been asked: say it in the chat too, with the link.

**Not every step.** A check that started, a push, a file written, a red check you are already correcting are not messages. If the user can neither do anything with it nor
would be surprised not to know it, leave it out. What they have to do comes first, what you did comes after.

## What you wait for has to wake you

The silence is usually not a choice: the agent started the checks, ended its turn, and nothing called it back when they finished. So before you end a turn with something
running, one of these is true:

- it will wake you: a subscription to the pull request, a command in the background that reports its end, a scheduled check. Use what the tool you run in has;
- or you stay until it ends, when it is a matter of minutes;
- or you tell the user, now, that nobody will tell them: what is running, the link, and when it is worth looking.

Never "I'll let you know" without the first.

## Said once is not enough

They can forget. What waits for them is repeated, short, until it is settled or they set it aside:

- **at the start of every conversation**, before the new work: `show_state.py` prints it, from `scripts/waiting.py`;
- **at the end of every turn** where it is still open: one line, the link and since when, not the whole explanation again;
- **by itself**, where the tool can schedule a message: once after a few hours, then once a day. After three with no answer stop, and say in the third that it
  stays in the list. Never in the night, and never a new scheduled job in the project for this: those are asked (`jobs.md`).

**They said "later", or it cannot be decided yet** (after three weeks of use, when the supplier has answered): write the day down at once, or the next conversation asks again.

```bash
python3 <skills>/dev-flow/scripts/waiting.py <root> --later 34 --until 2027-01-21 --why "<their words, or what has to happen first>"
```

It leaves a comment on the question or the pull request. Until that day the list shows it under *For later*, not among what waits, and you do not name it at the end of a turn; from
that day it is asked again. They gave no day: take a sensible one, a week for a plain "later", and tell them which, instead of asking. **A stage needs nothing**: it goes under *For
later* by itself until the sprint before it is done (`scrum/references/planning.md` §Stages); give it a day only when it waits for more than that sprint.

## The list

```bash
python3 <skills>/dev-flow/scripts/waiting.py <root> [--repo <owner/name>]
```

Without options it reads GitHub and writes nothing: the open pull requests whose checks have ended, with the link and for how long; those that are still an agent's work (red, in conflict); the
issues with `needs decision`. No model, a few free requests. Run it also when you come back to a project after other work, and before you say that nothing is pending.

A pull request that changes the checks themselves is listed apart, green or not: no agent may merge it, so it is the user's. Only an update of git-flow identical to dev-flow's is listed with the others: `merge` lets an agent do it. Of the others the list does not know **who** merges: that is `git-flow/SKILL.md` §Who merges, or the user where there is no git-flow. Yours to merge: merge it, do not announce it as
theirs. It does not see a question left in a chat, a trial by eye, a tracker other than GitHub: those are yours to remember. Bugs have their own list,
`bug-triage/scripts/triage.py report`.

## With nobody there

An autonomous run asks nothing and still tells: its last message, or its report, opens with what waits for the user, each with its link and one line.
