# The dynamic level — Strix, on request only

The scan and the review read code. This level attacks the running app, and reports a problem only when an
exploit actually worked. It is worth its cost before a first public launch, or when the app holds
sensitive data or takes payments. It is never part of a default run, a gate or a scheduled job.

[Strix](https://github.com/usestrix/strix) (`strix-agent` on PyPI, Apache-2.0) runs AI agents inside a
Docker sandbox. Flags and environment variables below were read from the published 1.8.1 wheel, and models and
durations from [its documentation](https://docs.strix.ai/llms-full.txt), on 2026-12-28. **No run was made yet**: it was installed and
started with the settings of step 4, which it accepts, up to its first call to the model.

## 1. Authorization — first, and said out loud

Before anything is installed or started, tell the user, in these terms, and wait for a yes:

> Strix will attack **<the exact URL>**, which runs your app with test data. It sends real attack
> requests: it may create, change or delete data in that environment. I will not point it at production,
> at a domain or service that is not yours, or at a third-party API the app calls. It takes about **<time>** and
> spends at most **<$ cap>** on your model key, which is billed apart from a Claude subscription. Go ahead?

The rules behind that sentence, none of which a user's "just run it" overrides:

- **Only the user's own app**, in a copy made for this run: `test-environment.md`, on this machine or as a preview.
- **Never production with real data.** A preview connected to the production database counts as
  production: ask which database the target uses.
- **Never a third party.** If the app calls Stripe, Supabase or another API, those are not targets; say
  so in the instruction (step 4).
- One yes covers one run against one URL. A second target is a second question.

## 2. Prerequisites

- **Docker running** (`docker info` answers), with room for Strix's sandbox image: about 11 GB. Pull it first,
  `docker pull ghcr.io/usestrix/strix-sandbox:1.4.2`: when the download fails, Strix still prints "Docker image ready" and goes on. In a cloud agent, the
  network must allow `ghcr.io`, `pkg-containers.githubusercontent.com` and the model provider's host.
- **A model provider key, on the user's account.** Strix needs `STRIX_LLM` (the model name) and usually
  `LLM_API_KEY`. It does **not** use the Claude subscription; it can use a ChatGPT subscription through
  `strix auth login chatgpt` and `STRIX_LLM=chatgpt/<model>`. The user puts the key in their own shell, or in the
  environment's secrets: never ask them to paste it here, never write it to a file. A key made for this, with its own
  spending limit at the provider, is the safest: delete it after.
- **A model that accepts the work.** Strix's documentation says that Claude and GPT models need their maker's
  cybersecurity access program, or they may refuse; it recommends GLM-5.3 (`openrouter/z-ai/glm-5.3`). Read the current
  list before choosing: it changes. Say which country and company would read the app's pages.
- **Install with `pipx install strix-agent==1.8.1`**, after asking. Not the `curl | bash` script. A newer version is a
  decision: check the flags of step 4 first.
- **`export STRIX_TELEMETRY=0`**: it is on by default.

## 3. A test user, made for the run

A grey-box run finds what matters most here, IDOR between accounts. Create **two** test accounts in the
target environment (sign-up through the app, or the project's seed script), each owning at least one
object — a note, an order, a booking. In the copy they come from the seed (`test-environment.md`). Record the
credentials in the instructions file of step 4, not in chat.

## 4. Run

Put the instructions in a file, so the credentials stay out of shell history:

```text
# strix-instructions.txt (outside the repository; delete after the run)
Test only <URL>. Do not send requests to any other host.
Two test accounts: A = <email>/<password>, B = <email>/<password>.
Each owns objects. Try to read, change and delete A's objects while signed in as B, through
the pages, the Server Actions (POST with a Next-Action header) and the /api routes.
Focus on broken access control (IDOR), authentication, injection and data exposure.
```

```bash
mkdir -p ~/security-audits/<project>/strix && cd ~/security-audits/<project>/strix   # it writes where it starts
strix -n --target http://localhost:3100 --instruction-file ./strix-instructions.txt \
      --scan-mode standard --max-budget 10
```

**Say it in the chat when it starts**: what is attacked, why, how long it should take, the cap. **And when it ends**: what it
proved, how long it took, what it spent. Run it in the background, so the chat is not blocked.

If you already suspect a hole, do not write it in the instructions: a run that is told where to look does not show
whether it finds things.

- `-n` runs headless and exits at the end; with any finding it exits **2**, which is the result, not a
  crash.
- `--scan-mode` defaults to `deep`, the most expensive: one to four hours by its documentation. Start with
  `standard`, about half an hour. `quick` takes minutes.
- `--max-budget` stops the scan cleanly at that model spend. Agree the number with the user first. With a ChatGPT
  sign-in there is no bill to cap: add `--max-turns`.
- `--target` can also take a local directory, which Strix mounts **writable** into the sandbox. Do not
  point it at the repository: give it the URL.

## 5. Results

Strix writes to `./strix_runs/<run>/`: `penetration_test_report.md`, one file per finding under
`vulnerabilities/`, and `vulnerabilities.json`. Read each finding and its proof.

- Repeat each exploit yourself on the copy, before deleting it. What you cannot repeat is a false alarm: count it,
  and say how many there were.
- Each proven finding enters the same report as the scan and the review, **marked "proven"**, and goes
  above every unproven one. It goes to `bug-triage` with `file --security`: never on a public issue.
- Record the run in `meta.json#security.dynamic`:

  ```json
  "dynamic": { "ran_at": "<ISO-8601 UTC>", "tool": "strix", "proven": 1 }
  ```

- `strix_runs/` holds the test credentials and working exploits. It stays outside the repository, and out of public
  places. Delete the instructions file, then the copy: `attack_env.py down <id>`. Strix removes its own sandbox; its image
  stays, for the next run, until the user wants the space back.
- A run with nothing proven is not a clean bill: it means these agents, in this budget, did not get in. If it stopped at
  the cap (`run.json`: status and cost), say that it did not finish.

## 6. Cost

Every run spends model tokens on the user's provider key, at that provider's prices, plus the time of a
Docker sandbox on this machine. **Strix publishes no figure per run.** What others wrote, read on 2026-12-28:

- [A university review](https://www.unomaha.edu/ai-ccore/blogs/strix-review-security-testing-for-vibe-coders-who-actually-care.php):
  $3 to $5 for `quick`, $10 to $20 for `deep`, over $50 on large apps.
- [One measured run](https://protego.me/blog/strix-ai-pentester-honest-review): about $17 in ten minutes of `quick`, with Claude
  Sonnet at list price and 5.7 million tokens read. A cheaper model would cost less; nobody measured how much.

So the honest answer is the cap, not an estimate. Say it before the run, and what it spent after. Strix tracks
tokens and an estimated cost per run; the provider's own usage page is the figure to trust.
