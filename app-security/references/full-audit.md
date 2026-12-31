# The full audit — Cloudflare's skill, on request only

Every file of the project is read by an agent that looks only for holes, and a second agent tries to refute each
finding. It is strong where the scan is blind: logic, such as one customer opening another's receipt by changing
the number in the address. It is also the most expensive thing this suite can start.

It is not copied here. It is [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill)
(MIT), run from a pinned copy. Nothing ties the project to Cloudflare: the scripts run locally, and the code goes
only to the model provider of the agent already in use. Read at commit `ff8913ca`, 2026-12-28.

## 1. Only when the user asks

- **Never started by anything else**: not by the pre-deploy gates, the debt audit, a scheduled job, or an agent
  running unattended. There, the most it may do is write one line saying that the audit exists.
- **One yes, one audit.** "Run it before every release" is a standing order for spending: say what each one costs,
  and still ask each time.
- Worth naming, once, before a first public launch, with payments or sensitive data, or before handing an app to a
  client. On a prototype say that the scan and the review are enough.
- One pull request is not this: `change-review.md` takes a minute. A second run that reads only what changed is §6.

## 2. Get the pinned copy

It needs git, Node 18 or later, and an agent that can start sub-agents.

```bash
python3 <skills>/app-security/scripts/change_review.py prepare   # Node, and the pinned commit; it does nothing when they are there
SKILL_DIR=~/.cache/dev-flow/security-audit-skill/skills/security-audit
```

It is per machine: a new cloud environment starts without it, and `show_state.py` says so.

**Do not install it in the agent's skills folder.** Its own triggers ("security audit", "find vulnerabilities")
would then answer in place of this skill, without the question of §3. A newer commit is a decision: read what
changed, then move the pin here.

## 3. The estimate, then the question

The estimate is free: it reads the files, starts no agent and sends nothing.

```bash
node "$SKILL_DIR/advise.cjs" --repo <project-root>
```

It prints the number of agents, the hours at effort `medium`, the steps, its warnings, and its own questions. If it
stops with exit 11, git tracks symbolic links: show the user the list and let them choose. Then ask **one**
question that holds everything, in the user's language, with the numbers of this project:

> The full audit of **<project>** would start about **<N> agents** and take about **<H> hours**. On a subscription
> it costs nothing extra but uses a large part of your plan's limits, and other work may have to wait; paid by use
> it is roughly **<$ range>**. It reads the code and runs none of it. It would also send the names and versions of
> your **public** packages to the OSV vulnerability database and the package registries, and may download the
> source of up to five of them; I can leave both out. Each finding it confirms then goes through triage, and
> serious ones cost one more agent each. Shall I start?

- **The dollars** are not in the script's output. Cloudflare measured $17 for 47 units, $20 for 65, $31 for 56 and
  $51 for 183, at effort `medium`: about $0.30 to $0.55 a unit. Multiply by the units `advise.cjs` prints, and call
  it a rough figure. It depends on the model and its price.
- **Subscription or pay-as-you-go**: know which before asking. Signed in with a Claude plan, `claude -p` uses the
  plan's limits ([Anthropic's help page](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan),
  read 2026-12-28); with an API key in the environment the same command spends money. Other agents: their own terms.
- **Effort `medium`** unless the user wants more depth: every figure above is for it, and `high`, the default of
  Cloudflare's scripts, costs more. Pass it explicitly. This is the one place where the project's effort for deep work does not
  decide: the model comes from there (`dev-flow/references/levels.md`), the effort from this question.
- **Offer, do not add**: a second pass on the most open units (about a third more reviewers), or a threat model
  file first. For a project where a hole would be serious, say that one run finds about half of what several find.
- Without the packages step, the audit says that dependencies were not checked. The scan of this skill covers known
  advisories anyway.
- **The yes covers these steps and this estimate.** If the agents still to start would take the total more than a
  quarter above the number given, stop, say why, and ask again.

*Measured on Mini Shop, 2026-12-28 (178 files, 20 units): 66 agents, about 1.3 hours; the estimate took seconds.*

## 4. Run it

**Say it in the chat when it starts**: on which commit, how many agents, the hours expected. Again if it runs a quarter
past them. **And when it ends**: the result and how long it really took.

Read `$SKILL_DIR/UNIT-REVIEW.md` from §Quick start and follow it: it owns the steps and their order. What this
suite adds:

- **Isolation.** Cloudflare recommends a container or a virtual machine, with the project mounted read-only. An
  agent's cloud machine is one. On the user's own computer, with their own code, say so and go on if they agree;
  with code from someone else, insist.
- **Start outside the project**, on a clean checkout of the commit to audit.
- **The output stays outside the repository**, readable only by the user:

  ```bash
  OUT=~/security-audits/<owner>-<repo>/<YYYY-MM-DD>; mkdir -p "$OUT" && chmod 700 "$OUT"
  ```

- **Reviewers only read.** With a command line (`claude`, `codex`, `opencode`), prefer
  `delegate/run-agents.cjs --harness <name> --effort medium`, after its `--self-test`: it takes shell, write and web
  away from each reviewer, and the replies do not fill this session's context. Exit 5 from the self-test means the
  limits do not hold: do not start. Without `--yes` it only prints what it would start; pass it after the user's yes.
- **The unit review, not the six-phase audit**: that one takes 120 to 150 agents and 6 to 9 hours, and Cloudflare
  measured fewer known defects found. Only if the user asks for it by name, with its own question.
- An interrupted run is not lost: a packet with a reply is not run again. If the plan's limit is reached, say what
  is done and what is missing, and resume when the user says.

## 5. After it

1. **Read `FINAL-REPORT.md` and its gaps.** A step that did not run is *not checked*, never clean.
2. **Open the code behind each finding.** No code ran, so these are leads: in Cloudflare's measurements most of the
   high ones were real, and about half of the medium and low ones were noise or overstated. Keep one only when you
   can name the file, the line, and what a stranger obtains. Drop the others with the reason.
3. **Hand each confirmed one to `bug-triage`**, one report each, with the key `audit/<finding id>`. Only an
   audit that starts from the last baseline (§6) keeps the ids: without one, look for the same hole among the open
   issues first. Severity and the fix are decided there, not here. Where a
   hole may be written is `bug-triage/references/security.md`: always `file --security`, which picks the place.
4. **Tell the user** in a few lines: how long it took, how many confirmed, the worst one first, what was not checked, the questions
   only they can answer (*Facts for the owners*), and where the report is.
5. **Record the run** with `append-history --skill app-security`, saying `full audit`, the commit and the date. In a
   public repository, no counts and no titles: `.workflow/meta.json` is public too.

**What stays private.** The report, `findings.json`, the SARIF file and `baseline.json` list holes that are still
open. Never in a commit, a public issue, a pull request, a chat others read, or a GitHub Actions artifact of a
public repository. On a cloud machine the folder disappears with it: before finishing, give the user the report and
the baseline as private files.

A clean report means that these agents, in one run, found nothing. It does not replace a test done by people. To
prove a finding on the running app, see `dynamic.md`.

## 6. The next one

With the last `baseline.json`, `--baseline <file> --stale-only` reads only the parts whose files changed: in
Cloudflare's measurements 16 to 20% of the tokens of a full audit (`UNIT-REVIEW.md` §Incremental audit). It is still
an audit on request: the same estimate and the same question. It can miss a hole that a change opens in code that
did not change, so it does not replace a full one before an important release.
