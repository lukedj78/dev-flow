# A copy to attack, and to throw away

Strix sends real attacks. They go to a copy of the app made for that run, from the exact version to test, with **its own
database and invented data**, and test keys. When the run ends the copy is stopped and deleted. **Production with real
data is never the target, whoever asks.**

## Where: one question per project

Asked the first time, saved as `attack_on` in `.github/security-review.json`, not asked again.

| | On this machine (`local`) | A preview on the project's host (`preview`) |
|---|---|---|
| Good when | the app starts with a command and its database can be a file or a container | it works only on its host: edge functions, a managed sign-in |
| Costs | nothing | the host's and the database's free plan, or money. **Ask before anything paid** |
| Watch for | what only the host does (headers, firewall) is not tested | the host's rules on security tests: read them first, today. The address is on the internet while it lives |

Propose `local` whenever the app can start there. A preview that uses the production database, or a copy of it, counts
as production: names and emails of real people do not become test data by being copied.

## On this machine

`scripts/attack_env.py` makes the copy, writes down what belongs to it, and deletes that and nothing else.

```bash
E="python3 <skills>/app-security/scripts/attack_env.py"
$E new --root . --ref origin/develop          # prints the id: a clean clone of that commit, no remote, no .env
$E check <id>                                 # exit 1: one of the project's real secrets is in the copy
$E run <id> -- pnpm install --frozen-lockfile
$E run <id> -- pnpm build
$E start <id> --port 3100 -- pnpm start       # waits until it answers
$E down <id>                                  # stops and deletes; exit 1 names what is left
```

1. **Variables.** Write the copy's own `.env` from the project's example file: a new random value for every secret, the test
   mode of payments (`sk_test_…`), and nothing for email, so that no message leaves. A key with no test mode stays empty:
   say which feature is not tested. Commands in the copy do not see this shell's variables, and do not start while a real
   secret or a live key is in it.
2. **Database.** A file inside the copy, or a container started with the label that `new` printed:
   `$E run <id> -- docker run -d --label dev-flow-attack=<id> -p 127.0.0.1:55432:5432 postgres:17`. With Compose, put the
   label on every service, volume and network, or `down` will not find them. Then migrations and seed.
3. **Two invented accounts**, each with something of its own: an order, a note. Prefer the project's seed. Without two
   owners nobody can prove that one reads the other's things.
4. **Look before attacking**: open the address, sign in, see the invented data. A copy that answers with an error page
   gives a clean report that means nothing.
5. **`down`, always**, also when the run failed or was interrupted. `$E list` shows copies left behind. Reports are saved
   outside the copy first.

*Tried on Mini Shop, 2026-12-28: install, build and start in 54 seconds; `down` left other processes, containers and
volumes alone.*

## As a preview

Create a deployment and a database **only for this run**, and note each one as soon as it exists:

```bash
$E note <id> --what "preview database" --ref <its id> --delete "<the command that deletes exactly that one>"
```

`down` never runs those commands: it lists them and does not call the copy finished until each is deleted and confirmed with
`$E gone <id> --ref <its id>`. Look at each before deleting it: the name and the date must be this run's. Protection on the
address stays on, with a bypass for the test only. **Not tried yet.**
