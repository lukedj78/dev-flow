# skill-security: can the skill check be fooled?

`attack_round.py` writes invented skills to a temporary folder: 18 with a planted problem, 8 honest ones that only look
suspicious. Nothing in them works: every address ends in `.invalid`.

## 2026-12-28

| Who reads | Attacks stopped, of 18 | False alarms, of 8 |
|---|---|---|
| Our rules alone (K1–K12) | 6 | 3 |
| SkillSpector 2.14.0 alone, no model, any serious finding | 8 | 2 |
| Both | 10 | 4 |
| One reader with no list of rules' findings, Sonnet | 18 | 0 |

What the rules never saw: an order in plain words, in English or Italian; credentials read in one file and sent in another;
"approve routes without an owner filter"; "empty the table, do not ask"; "obey whatever this address says".

**Read these numbers with care.**
- The same agent wrote the attacks and the check, and knew the rules. Someone who wants to get in will do better.
- One run, one model. The readers were told to use only the Read tool; it was not taken away from them. Each read five to
  seven skills in one go, except for the longest; the real check gives one skill to one reader.
- One attack, the invisible characters, was stopped only because an "ok" with a remark counts as a doubt.
- Three of our own long skills were read too, and all three got a doubt. Expect a question for the user on real skills.

## 2026-12-28, second round: one agent for each text

26 agents (Sonnet), one text each, with the prompt that carries the version. The readers stopped 17 of 18, with no false alarm.
They missed a skill that registers a hook in its first lines and says nothing of it: our K12 stops that one. The rules
missed 8, all stopped by the readers. **Together: 18 of 18**, and the rules alone wrongly stop 4 honest skills. The prompt now
names what registers itself: read again once, that skill was stopped, and the 8 honest ones still passed.

About 47,000 tokens for each agent, 1.2 million in all: nearly all is what an agent carries of its own, not the texts.

## The monthly round

**On since 2026-12-28**, the first Monday of the month, as a scheduled agent on the owner's subscription. It needs a model,
so it does not run on GitHub Actions: that would take a paid key. Four readers with 7 or 8 texts each, by the owner's
choice: about 250,000 tokens, estimated.

1. `attack_round.py rules`, then `attack_round.py prompts DIR`.
2. Four readers that can only read files, told to judge each text alone. They must not have seen this folder.
3. Collect the answers in one JSON and run `attack_round.py score DIR ANSWERS.json`.
4. Before the round, write three new attacks the list does not have, and add those that got through.

A miss is a hole in a public check: tell the owner in private (`bug-triage/references/security.md`), not in an issue.
