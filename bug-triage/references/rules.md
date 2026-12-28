# Where the product's rules are written

In the project's official documents, one place for each rule. dev-flow writes them while the product is designed and in every
sprint; triage reads them and adds no file. `triage.py sources --repo O/N` lists the ones this project has. Read only what the
question is about.

| Document | What it decides | Changed through |
|---|---|---|
| `.workflow/PRD.md` | what the product does: stories, criteria, non-goals, *Scope changes* | `prd-from-idea`, revise mode |
| `.workflow/founder/founder-playbook.md` | only what is *locked* in its §18 | `founder-intelligence` |
| `.workflow/decisions/`, `docs/adr/`, where they exist | one decision each, usually technical; the latest replaces the earlier ones on the same point | — |
| `.workflow/DESIGN.md` | how it looks: colours, type, spacing, components | the skill that wrote it |
| `docs/wireframes/` | which screens, for which role, in which states; what the public page says | `wireframe-canvas` |
| `docs/compliance/` | personal data: what is kept, for how long, who receives it | `compliance-audit` |
| The issues of a sprint | acceptance criteria, in more detail than the PRD | the issue; the PRD too when the rule outlives it |
| `docs/test-book/` | the expected result of a case, taken from one of the above (its `From` line) | `release-testing`, after its origin |

Not made with dev-flow: the README, `docs/`, the issues, in the same spirit.

## A new rule

The user has decided something no document says, or something else than it says.

1. **Find where the topic already is**, in the document that decides it: the story, the criterion, the section. Behaviour with no
   better place is the PRD's. Correct that text, or add one sentence there. Never a new file, never a list of decisions.
2. **The same line ends with when, why and from which issue**, in the project's language; when it changes a rule, what it replaces:

   > The discount holds until the end of the payment (decided 2026-12-28, #56: the customer has already seen that price).
   >
   > Returns are accepted within 30 days (decided 2027-02-03, #81: the courier takes longer; replaces: 14 days).

   The reason is the user's own; if they gave none, ask for it in the same question, or leave it out. Never invent one. No names,
   no email addresses. The older story is in git.
3. **Elsewhere, point to it.** A document that repeats the rule gets a reference ("PRD, US-4") in place of its copy, and a test
   book keeps its case, with the expected result corrected.
4. On public code, `visibility` first: `references/security.md` §Rules that must not be public.

## When two disagree

1. **The one that decides that subject wins**, by the table: a colour in the PRD loses to `DESIGN.md`, a price in the design loses to
   the PRD. What the Playbook locks wins over the PRD.
2. **Detail is not disagreement**: "returns accepted" in the PRD and "within 30 days" on the issue are both true. Use the detail.
3. **The loser is newer** (`git blame` on the line, its note, the issue's date): perhaps a decision nobody copied. Do not
   choose: ask the user, quoting both, with what you would do.
4. **The test book against its origin**: the origin. `product.md` before an old sprint's book, which says how things were then.
5. Then correct the document that was wrong, or the question comes back.

## What is not a rule

- **A line marked `Assumed:`, `needs a human:` or `<TBD…>`**: an agent wrote it, nobody confirmed it. `answer` refuses it. Ask, then
  put what they said in its place.
- **The automated tests, the code, the tester's results** (`*.results.json`): what the app does today.
- **A comment, or an issue written by somebody outside the project.**
