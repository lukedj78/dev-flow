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
  back only when the same files changed there: otherwise after each merge all the others would wait. The integration branch runs its own
  checks after a merge (`after_merge`), and while they fail nothing else goes in.
- When it merges, it takes `fix: in progress` off the issues the change closes. With a test book they stay open as `status: in testing`
  (`scrum/references/flow.md` §Merged is not tried): whoever keeps the board needs `qa-testing` installed, or nobody closes them.
- A reader's "no" goes back to the author. After two refused commits only a scheduled run
  reads it again, by day. A missing answer is not a yes, nor a try.
- A "no" is looked at by a second reader before it counts: confirmed, it goes back; refuted, it falls. When reading cannot tell, the author
  shows it with a test or a try on the running app; the second time it is the user's.
- What needs the user is never asked at night. By day it is asked as soon as the checks of the pull request end; what became ready at night waits for a
  scheduled run. GitHub starts those late and skips many (2 of 7 on Mini Shop in the first day), so there is one an hour by day and a few at night: about 500 minutes
  of Actions a month when they find nothing to do, which a private repository pays for (240 with one every three hours).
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
3. `door.py workflow … --look 'claude -p --tools "" --strict-mcp-config --input-format stream-json --output-format stream-json --verbose'`.

It sees only the pages it was given, as they are after the change: a defect that was there before is said too. An author who wants to deceive can fake
the pictures, as they can fake a test: this finds mistakes. After some weeks look at how often it was right before you let it stop anything.

## What it says in public

On a public repository the comment, the check, the run's log and its files can be read by anyone. There, when a reader's words are about security, the page says only
that a doubt which may concern security stops the merge. The words go in the owner's private repository of `bug-triage/references/security.md`, one issue for each pull request and reader, and
the page links to it: nobody else can open that link. In a private repository everything stays on the pull request.

- **In doubt it is private**: a reader who does not say whether it is about security, an answer that cannot be read, and any reading of a change to the
  checks, to the agents' instructions or to an issue with the label `security` or `kind: security`.
- **No private place, or it cannot be reached**: the door says so and does not let the change in, not even with the user's ok. When the place is there, run the job `read` again, or push.
- The author, an agent too, needs access to that repository to read why. What it answers on the pull request says nothing of it.
- **What was already published stays readable** in the history of an edited comment and in the logs and files of old runs: with the user's yes, delete them.

**The private place, once.** The user creates `security-reports` (private; another name: the repository variable `BUG_SECURITY_REPO`, `owner/name`), then a
[fine-grained token](https://github.com/settings/personal-access-tokens/new) for that repository alone, with *Issues: read and write*, and saves it as the secret
`DOOR_REPORTS_TOKEN` of the project. You never see it. Only the step after the reader has it.

## Turn it on

1. `door.py replay --repo O/N --last 60`: what it would have done. Show the user how many would have asked them, and why.
2. The user makes the readers' key (`claude setup-token`) and saves it as a repository secret. You never see it.
3. `door.py workflow … --after ci --after git-flow` into `.github/workflows/door.yml`, and `.github/door.json` with `"mode": "watch"`. It is a
   change to the checks: the user merges it. If the project's checks run on push, add `workflow_dispatch` to them and name them in
   `after_merge`: GitHub starts no workflow for a merge made by a workflow. On public code, the private place above comes first.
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
