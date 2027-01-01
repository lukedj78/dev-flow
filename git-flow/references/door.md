# The door — a program merges, not the agent that wrote the code

`scripts/door.py`, optional, one integration branch per project. Without it the agent merges with `gitflow.py merge` (`SKILL.md` §Who merges), and what
holds it is a rule it follows. With it the merge needs a check, `door`, that a GitHub Actions workflow gives after reading the change again.

| Weight | Read from | Goes in |
|---|---|---|
| low | nothing below | the project's checks, one reader who looks for harm |
| medium | more than 40 lines of logic; words of data, access or payments around the change; `risk: medium`, S3 | and a second reader who compares it with the request |
| high | files of money, access or data; a removed test; more than 400 lines; `risk: high`, S1, S2 | the same two at the deep level, then the user's ok (`"high": "alone"`: without it) |
| the user's, whatever the weight | data deleted, the database's shape, the checks and the agents' instructions, `.workflow/meta.json`, what is installed or run, a fork, a reader who says "a rule changes" | the user's ok, asked between 8 and 20 (`workflow --day`) |

- A label raises the weight and never lowers it. A reader gets the request, the lines and the whole files, never the author's description.
- `PRD.md`, `DESIGN.md`, `sprints.md` and the pages on how to try a feature are at least medium: every new feature writes there. A rule that neither the
  request nor a recorded answer of the user (`bug-triage`) holds is the user's.
- The readers see the change as merged with the integration branch of today, and the files that use what changed. A branch that is behind goes
  back only when the same files changed there: otherwise after each merge all the others would wait. While the checks of
  the integration branch fail, nothing else goes in. They run twice a day (`module-add/references/module-ci.md` §Minutes), so a fault born from two changes together is
  found some hours later, and later still if something is merged in the minutes they take.
- When it merges, it takes `fix: in progress` off the issues the change closes. With a test book they stay open as `status: in testing`
  (`scrum/references/flow.md` §Merged is not tried): whoever keeps the board needs `qa-testing` installed, or nobody closes them.
- The author has the same texts read before the push, so that the door finds less (`SKILL.md` §Before the push, somebody else reads it). It does not know, and judges all the same.
- A reader's "no" goes back to the author. After two refused commits only a scheduled run
  reads it again, by day. A missing answer is not a yes, nor a try.
- A "no" is looked at by a second reader before it counts: confirmed, it goes back; refuted, it falls. When reading cannot tell, the author
  shows it with a test or a try on the running app; the second time it is the user's. When the change is the user's anyway, the doubt goes to them at once.
- **A change that moves the commit of a program** (dev-flow, in `door.yml` or in the checks): the readers get what is new in it between the two commits, in the folders that the
  project's file names, and the names of the rest.
- What the product takes away, skips or refuses without telling who uses it is a "no", unless the request wants it silent.
- It starts once for each commit, when the project's checks end green, and when a draft becomes ready (git-flow's own workflow, version 13 or later, tells it by the title of its run,
  which GitHub writes in the run's `name` too: who looks for those runs goes by the file, not by the name `git-flow`). On red checks it says nothing:
  GitHub shows them already. A check that ends just after waits for it two minutes at most.
- What needs the user is never asked at night. By day it is asked as soon as the checks of the pull request end; what became ready at night waits for a
  scheduled run: three by day and one at night. GitHub starts those late and skips many (2 of 7 on Mini Shop in the first day): *Run workflow* starts one by hand.
- It is asked once for each commit, and GitHub keeps the question open for 30 days. **Keep a pull request a draft while you still push to it**: by day each
  commit with green checks is read, and asked again if it needs the user. The question on an older commit lets nothing in.

## What it sees

Optional. The project's own checks photograph its pages and one more reader, without tools, looks at the pictures. **It only says what it sees**: a line on
the pull request, *Looks (only says)*. It stops nothing and lets nothing in, and when nobody looked the line says that.

**The door never opens the app itself.** That would run the pull request's code in the run that decides the merge, where it could try to hand in a reader's answer in its place. The
project's checks run that code already, read-only and without the door's secrets; from there the door takes only files that begin like a PNG, JPEG or WebP.

1. In the job of the checks that builds the app, after its tests (`fetch-depth: 0` on the checkout, Node 22 or later). It changes the checks: the user merges it.

   ```yaml
      - name: Photos for the door
        if: github.event_name == 'pull_request'
        continue-on-error: true   # a photo that fails is not a red check
        timeout-minutes: 4
        run: |
          git init -q "$RUNNER_TEMP/dev-flow" && git -C "$RUNNER_TEMP/dev-flow" fetch -q --depth 1 https://github.com/lukedj78/dev-flow <commit>
          git -C "$RUNNER_TEMP/dev-flow" checkout -q FETCH_HEAD
          python3 "$RUNNER_TEMP/dev-flow/git-flow/scripts/photos.py" --start "pnpm start --port 3311" --url http://localhost:3311 \
            --out "$RUNNER_TEMP/photos" / /cart
      - uses: actions/upload-artifact@v6
        if: github.event_name == 'pull_request'
        with:
          name: door-photos
          path: ${{ runner.temp }}/photos
          if-no-files-found: ignore
          retention-days: 3
   ```
   It starts nothing when no screen changed (components, styles, texts, pictures). Each page is taken at 1440 and 390 px. Four pages are enough to begin:
   the door looks at 20 pictures at most, and a long page is more than one. The server needs the same variables that the browser tests give it, with made-up data: **on a public
   repository anyone can download the photos**.
   **Minutes of Actions, which a private repository pays for**: the photos start no job. Four pages of Mini Shop took 26 seconds, on a machine of ours; the reader
   works in the job of the first one. So at most a minute or two for each push that changes a screen, by estimate, and a few seconds for the others. They are taken on a draft too: when it stops being one the checks do
   not run again, and the last commit would have no photos. A project whose last push comes after the draft adds `&& !github.event.pull_request.draft` to both steps.
2. A page that needs somebody signed in, or a full cart: a browser test of the project already gets there. Let it save its picture in the same folder.
   With `ci_scope.py` (`module-ci.md` §Minutes) add `&& steps.scope.outputs.full == 'true'` to both steps.
3. `door.py workflow … --look 'claude -p --tools "" --strict-mcp-config --input-format stream-json --output-format stream-json --verbose'`.

It sees only the pages it was given, as they are after the change: a defect that was there before is said too. An author who wants to deceive can fake
the pictures, as they can fake a test: this finds mistakes. After some weeks look at how often it was right before you let it stop anything.

## What it says in public

On a public repository the comment, the check, the run's log and its files can be read by anyone. There, when a reader's words are about security, the page says only
that a doubt which may concern security stops the merge. The words go in the owner's private repository of `bug-triage/references/security.md`, one issue for each pull request and reader, and
the page links to it: nobody else can open that link. In a private repository everything stays on the pull request.

- **In doubt it is private**: a reader who does not say whether it is about security, an answer that cannot be read, and any reading of a change to the
  checks, to the agents' instructions or to an issue with the label `security` or `kind: security`.
- **When it is the change that makes it quiet, the page says that**: the checks, the agents' instructions (`.workflow/meta.json` is among them, so each new version recorded there too) or a secret.
  The doubt can then be about anything. It never says whether the reader spoke of security.
- **The private place is missing: every reading says so from the first one**, also on a change that goes in. Tell the user then, with the steps below: later, a doubt stops a change and its reason is lost.
- **No private place, or it cannot be reached**: the door says so and does not let the change in, not even with the user's ok. A doubt then stops the change where it is and does not
  go back to the author, who would not know what to put right; a "no" that a second reader did not refute does go back. When the place is there, run the job `read` again, or push.
- The author, an agent too, needs access to that repository to read why. What it answers on the pull request says nothing of it.
- **Without the private place** the author can read the change again on their own computer: `door.py packet --repo O/N --pr 12 --out DIR` writes the texts that the readers got and says how to
  ask. It is another reading, not the same words. Its answers stay off GitHub.
- **What was already published stays readable** in the history of an edited comment and in the logs and files of old runs: with the user's yes, delete them.

**The private place, once.** The user creates `security-reports` (`https://github.com/new?owner=<owner>&name=security-reports&visibility=private`; another name: the repository variable `BUG_SECURITY_REPO`, `owner/name`), then a
[fine-grained token](https://github.com/settings/personal-access-tokens/new) for that repository alone, with *Issues: read and write*, and saves it as the secret
`DOOR_REPORTS_TOKEN` of the project. You never see it. Only the step after the reader has it.

## Turn it on

1. `door.py replay --repo O/N --last 60`: what it would have done. Show the user how many would have asked them, and why.
2. The user makes the readers' key (`claude setup-token`) and saves it as a repository secret. You never see it.
3. `door.py workflow … --after ci` into `.github/workflows/door.yml`, and `.github/door.json` with `"mode": "watch"`. It is a
   change to the checks: the user merges it. `--after` is the name of the workflow of the project's checks; with more than one, the slowest.
   Leave `after_merge` out: the clock checks the integration branch. A project that wants every merge checked names its workflow there, with `workflow_dispatch` among its
   triggers, because GitHub starts none for a merge made by a workflow, and pays for a whole run each time. On public code, the private place above comes first.
4. For the user's ok: *Settings, Environments*, `door`, *Required reviewers*. On a private repository GitHub has it
   [only above the Team plan](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments): not on Free, Pro or Team. With no
   person named there the door refuses the ok instead of taking it for given.
   The readers' command with `--output-format json` puts on the pull request how many tokens they used.
5. Some days in `watch`: agents go on merging after `ready`, and the door reads those changes too, also after the merge. Then `"mode": "on"`, and `door` (source: GitHub Actions) among the required checks of the integration branch.

## Change the door of a project that has one

**The door runs from the integration branch**, so on the pull request that brings the new `door.yml` it is still the old one that reads and writes. On public code, when the
new one publishes less, it must not read that pull request: pause it first. The user presses, or says yes to who can.

1. **Now**: keep that pull request a draft, which the door does not read. Do not run its checks again, nor an old run of the door: a run repeated uses the old file.
2. *Actions*, `door`, the *…* menu, *Disable workflow* ([GitHub's page](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)). A run that is already going does not stop:
   wait for it. Is `door` among the required checks of the integration branch (`verify`, or *Settings, Rules*)? Then without it nothing can be merged: the user takes `door` off that rule and puts it back in step 5.
3. Push the new `door.yml`, wait for the other checks, take the pull request out of draft. The user merges it.
4. When its checks have ended, *Enable workflow* in the same menu. What ended during the pause is not sent again: the next run, by the clock or with *Run workflow*, reads the open pull requests
   that the door has not judged yet, with the new file. One merged during the pause is not read.
5. Put `door` back among the required checks, if it was there, and look at the first reading: comment, summary, files.

During the pause the project's checks, the gate and `security-review` hold as before; a door that is on merges nothing. **Deleting a comment of the door makes it forget** that it read that
commit: it reads it again. What an old run left (log, summary, files) goes only with the run: open it, *…*, *Delete workflow run*.

## What it costs

A private repository pays for the minutes, and GitHub rounds each job up to a whole one (read 2026-12-31:
[prices](https://docs.github.com/en/billing/reference/actions-runner-pricing), [machines](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)).
The door and git-flow's checks read and compare, so they run on `ubuntu-slim`: one processor, a third of the price, 15 minutes at most for a job. The readers of one pull request share a job.
On Mini Shop, 63 pull requests in two days, the door took 9 minutes each before this; the estimate after is the worth of 2. Not measured yet.

A project that has a door already: update git-flow first (`gitflow.py setup`), then write `door.yml` again as below, and take `after_merge` out when its checks run by the clock.

## What it does not do

- **It does not use the app.** At most it looks at pictures of it (§What it sees) and says so. A page that looks wrong goes in if the code reads right: the project's own browser tests and `qa-testing` stop that.
- **An agent with the owner's account can still take the wall down**: it can edit the rulesets, press the environment's button, write the issue it is
  judged against. What closes this is an account or a token for the agents without those rights.
- A workflow added on a branch could write a check with the same name. The door never lets such a change in by itself, but whether GitHub
  takes that check for the required one was not tried.
- Whether words are about security is the reader's own judgement, except on the changes listed above. One that says no by mistake is published.
- Readers are the same model as the author. Fresh eyes, not different ones.

Verified: the decisions on made-up answers of GitHub (`test_door.py`), the weight on a real project's merged pull requests, the readers on four
changes, what is public and what is not with a made-up private repository. The photos were taken on Mini Shop's real pages. Not verified: the workflow on GitHub Actions, the button, the required check,
the reader of the pictures on a real pull request.
