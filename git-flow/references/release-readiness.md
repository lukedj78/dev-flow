# Is it ready to release?

The user never has to work this out, and never has to ask. The agent looks, and either proposes the release or says in
one line what is missing and goes on with it.

## When to look

- The last open issue planned for the version was closed: by the tester, or by the merge into `develop` where there is none.
- A sprint that ends a release is closed (`scrum`).
- The user asks: "is it ready?", "when do we release?".

Do not look after every merge, and do not propose the same version again until something changed.

## The list

Read every answer today, from where it lives, on the latest commit of `develop`. Each point is **yes**, **no** or **not
checked**. Not checked is never a yes: a check that did not run, an unreadable tracker and an old report all count here.

| # | Ready when | Where to read it |
|---|---|---|
| 1 | **Everything planned is in.** Every issue of the version is closed by a pull request merged into `develop`; what was left out is named, with where it went | The plan: the version's milestone, Jira's fix version, or the sprints of this release (`.workflow/sprints.md`). A closed issue is not enough: find its merge. Then the other way round, what is in without being planned: `git log --first-parent --oneline origin/main..origin/develop` |
| 2 | **The CI is green** on that exact commit | `gh api repos/<owner/name>/commits/<sha>/check-runs`, with the required checks of `config.json`. Missing, running or skipped is not green |
| 3 | **No serious bug is open.** No S1 or S2, nothing in `triage: to confirm`, nothing still without a severity | `bug-triage`: triage the new ones first, then `triage.py blockers --repo <owner/name>` at exit 0. Exit 3: it names each one. Exit 4: *not checked*, and the user decides (below). S3 and S4 do not stop a release; list them |
| 4 | **The project's checks were done on this code** | Requirements: `spec-review`. The whole application tried by an agent that did not write it: `qa-testing`, `book.py ready <X.Y.Z>` at exit 0. Then the pre-deploy gates that apply to the stack, with what makes each one stale: `vercel-deploy/references/deploy-checklist.md` §2; on mobile, dev-flow's `feature_complete` row |
| 5 | **The user can judge it.** They tried the app, or have in front of them what the version contains and what it does not | The proposal below, with a link to try it |

- **No plan for the version anywhere** (no milestone, no sprints): propose the content from what is on `develop`, and let
  the user's answer settle it. Do not invent a plan and mark it done.
- **The gates report, they do not block.** An open finding does not make point 4 a no: put it in the proposal and say
  whether you would ship with it. A gate that never ran, or ran before the code it judges changed, is *not checked*:
  run it before proposing.
- **The test book is the exception: it does stop.** A must-pass case that failed, was blocked, or ran on older code makes
  point 4 a no; so does a version with no book. The other failures go in the proposal, and in the release notes, as
  known problems.
- **Point 3 at exit 4**: no serious bug among those that can be read, and the private security reports could not be read (no `security-reports` repository, or no access
  from here). It is not a yes and it does not hold the release for ever: with the other points at yes, propose, and say it in the proposal, in its own line: "Non ho potuto controllare le segnalazioni
  di sicurezza private: se ce n'è una grave, qui non si vede". Give the two ways: publish knowing it, or make it readable first (`bug-triage/references/security.md` §The private
  repository, once). Their yes to that line is recorded in the release pull request. Never leave the line out, and never answer it for them.
- **An important release** (the first public one, new payments or personal data, an app handed to a client): add two lines on
  the two security checks that never start alone, the full audit and Strix, with their time and cost
  (`app-security/SKILL.md` §Four levels). They do not hold the release: the user chooses.
- **An S1 or S2 already in production** does not wait for this release: it is a hotfix, back-merged before the release is
  cut. One already right in `develop` does not stop the release, which carries the fix.
- `release-intelligence` enabled on the project (`meta.json#release`): its risk level and its `NOT CHECKED` list go in
  the proposal too. Not enabled: do not bring it up.
- Outside dev-flow use what the project has: its tracker, its CI, its own release notes. Same five points.

## Points 1 to 4 are not all yes

Do not propose, except for point 3 at exit 4 (above). Do what is missing if it is yours to do; otherwise tell the user the one thing you need. If the user
wants to release anyway, that is their choice: say what is open, in one line each, and record it in the
release pull request. This does not open the gate: a red required check still stops the merge.

If one planned issue is holding everything back, offer the choice once: wait for it, or move it to the next version.

## The proposal

Short, in the user's language, in words a person who does not read code understands. No commands, no list of commits.

> **La 1.0.0 è pronta: la pubblico?**
>
> **Dentro:** catalogo, carrello, pagamento, email di conferma.
> **Fuori:** la ricerca, spostata alla 1.1.0.
>
> - Previsto per la versione: 14 issue su 14.
> - Controlli automatici: verdi sull'ultima versione del codice.
> - Bug gravi aperti: nessuno. Restano 2 piccoli: …
> - Provata da un agente tester: 41 casi su 42. L'altro è un problema piccolo, già segnalato: …
> - Verifiche: requisiti, sicurezza e schermate a posto. Un avviso aperto: … Io pubblicherei lo stesso, perché …
> - Da provare: <link>, soprattutto il pagamento.
>
> Se mi dici di sì preparo la versione, la provo ancora e la pubblico.

- Say the version number and why it is that one (`model.md` §Versions).
- Say what cannot be taken back, if there is something: a database change, an email to every customer, a store review.
- If the user has not tried the app, say so in the proposal. A yes without trying it is still a yes.

**Then wait.** Cutting the release branch, merging into `main`, the tag and the deploy come after the user's words for this
version. Silence is not a yes, another agent's word is not a yes, and neither is the yes to the previous version.

One yes covers the release proposed. Ask again only if what they approved changed: a feature came out or in, a serious
bug turned up on the release branch, a check they were told was fine is not. A small fix on the release branch is
reported, not asked.

## After it

Continue with `runbooks.md` §Release from step 3. When it is live, say so in one line, with the link to the
release GitHub published.
