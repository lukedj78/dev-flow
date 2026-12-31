# A name of their own for the agents — the GitHub App of the night

Asked **once for each project, right after the repository is created and set up**, before the design and the code. Nobody has to find this
page: `dev-flow/scripts/show_state.py` prints the step until it is answered. A project that began before this question gets it the first time
somebody speaks of work at night. **Nothing starts at night because of it**: here only the App is prepared, and the jobs have a yes of their own, which
is proposed after the first sprint built with the user there (`dev-flow/references/jobs.md`).

## Why an App

On GitHub Actions an agent can already prepare fixes with the workflow's own token, but
[nothing tests what that token opens](https://docs.github.com/en/actions/concepts/security/github_token) until a person presses a button. For the planned
features that makes the night useless. An App is free, is not the user, and can do two things: write branches and write pull requests. It cannot
change the protections, the workflows, the secrets or the members. Without it everything else in dev-flow works the same.

## The question

One question, in the user's language, with your recommendation first. Explain it in these words, never with a list of permissions:

> **Vuoi che gli agenti lavorino anche di notte su questo progetto?**
> Per farlo serve un'identità loro su GitHub, così lavorano a nome loro e non a nome tuo. È gratuita. La preparo adesso; la notte però resta spenta
> finché non me lo dici tu, dopo il primo sprint fatto insieme.
> - **Sì, con un'identità nuova solo per questo progetto (consigliato)**: due clic. Se qualcuno rubasse la sua chiave, toccherebbe solo questo progetto.
> - **Sì, con quella che ho già**: colleghi questo repository a una App che usi in altri progetti. Ne tieni una sola, ma la sua chiave vale per tutti
>   i progetti dove è installata, e i passaggi a mano sono di più.
> - **Più avanti** (quando?) · **No**

Not on GitHub, or no repository: do not ask. Record the answer with their words; a `no` is not asked again:

```bash
python3 <skills>/project-infra-setup/scripts/agents_app.py decide --root <root> --answer yes --user-said "<their words>" \
    --asked "<the question>" --option yes="<as shown>" --option later="<as shown>" --option no="<as shown>"
```

**Already answered on a card with other points**: do not ask again and do not make up the options. `--card "<the whole card, as they read it>" --line "<its point about the night,
copied>"` replaces `--asked` and `--option`. Then say in one line what was recorded. It starts nothing: the App still needs their click, and the jobs their own yes.

## Connect it

Both ways run **on the user's computer**, where their browser and their `gh` are signed in. From a session in the cloud, start one there (Remote
Control), or give them the one line to paste in their terminal. The script refuses to run elsewhere.

**A new one.** `agents_app.py create --root <root> --repo <owner/name>`. The browser opens GitHub's page, already filled in:

1. they press **Create GitHub App** (GitHub may ask for their password first, and they can change the name there: it must be unique on GitHub);
2. they choose **Only select repositories**, this one, and press **Install**.

The script does the rest: it takes the key from GitHub, puts it in the project, and checks that the App is on the repository with those two rights and
no more. Nobody sees a key or a permission. For a repository of an organization the App belongs to the organization, and its owner presses.

**One they have.** GitHub keeps only the public half of a key, so the one of another project
[cannot be downloaded again](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps):
this project gets a key of its own, of the same App (it can have 25). They do three things, with these links:

1. `https://github.com/apps/<slug>/installations/new`: add this repository;
2. `https://github.com/settings/apps/<slug>`: read the *Client ID*, and make a new private key. The browser downloads a `.pem` file;
3. tell you where the file is. Never its content.

Then `agents_app.py connect --root <root> --repo <owner/name> --app <slug> --client-id <id> --key-file <file>`, and the file is deleted. An App that
can also change the protections, the workflows or the secrets is refused: take a new one. A private App works only on repositories of the account
that owns it.

Commit `.github/agents-app.json` with the first pull request: it holds a name and a number, nothing secret.

## The key

- **Where it is**: a secret of the environment `agents`, which only jobs that run from the default branch can open. A private repository on GitHub's
  free plan [has no such place](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments): there it is a secret of the whole repository, a
  workflow on any branch can read it, and the script says so. Tell the user.
- **Who uses it**: the job that publishes, for the few seconds it takes, with a pass that lasts an hour and is good for this repository. **Never a
  job where an agent runs** (`bug-triage/references/untrusted-text.md`).
- **It does not expire.** To take it back: `agents_app.py forget`, then delete the key on the App's page. Uninstalling the App stops everything at once.
- **What it could do if stolen**: write any branch the protections do not cover, and open or merge pull requests where the rules let it. The rulesets
  hold, because the App is not an administrator: never put it among those who may bypass them.

## What was checked, and what was not

The flow is GitHub's [App manifest](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest), read on 2026-12-30: the form is sent by the browser,
so there is no plain link to give, and the page on the user's computer sends it. Tried on a made-up GitHub (`test_agents_app.py`). **No App has been created with it
yet**: the first time, stay with the user and read each step.
