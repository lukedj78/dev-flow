# Stack decisions

Read when a project leaves `prd_drafted` for scaffolding, or when an agent comes into scope.
Moved out of `dev-flow/SKILL.md` on 2026-10-17 to cut the router's every-turn cost; SKILL.md keeps an
index line pointing here. The text is unchanged.

When transitioning out of `prd_drafted` and into scaffolding, the user has to choose a stack. The orchestrator should ask once and persist in `meta.json#stack`. Sensible default-bundle suggestions:

| Profile | framework | ui | auth | db | payments | deploy |
|---|---|---|---|---|---|---|
| **SaaS B2B** (web, distinctive brand) | next | shadcn | better-auth | neon-drizzle | stripe | vercel |
| **SaaS B2B** (web, low-maintenance UI) | next | base-ui | better-auth | neon-drizzle | stripe | vercel |
| **B2C consumer** (web) | next | shadcn | clerk | supabase | stripe | vercel |
| **Marketing site** | next | shadcn | null | null | null | vercel |
| **Internal tool / enterprise** (web) | next | mui | better-auth | neon-drizzle | null | null |
| **Editorial / distinctive brand** (web) | next | shadcn | better-auth | neon-drizzle | null | vercel |
| **Headless + a11y-first** (web) | next | base-ui | better-auth | neon-drizzle | null | vercel |
| **Mobile app (iOS+Android)** | expo-rn | nativewind | supabase | supabase | revenuecat | eas |
| **Mobile app, custom backend** | expo-rn | nativewind | custom-rest | custom-rest | revenuecat | eas |
| **Monorepo (web + mobile)** *(planned)* | monorepo | `{web: <shadcn\|base-ui\|mui>, mobile: nativewind}` | supabase | supabase | revenuecat + stripe | eas + vercel |

Ask the user the project type, propose the bundle, let them override individual choices. Don't ask 6 separate questions when one ("what kind of app?") plus a confirmation gets you there.

### The list of choices — every one asked, then read back (a gate since 2026-12-30)

A question that a skill forgets leaves a default behind, and the user finds out when the product is built. So the choices that are theirs are
a list, `dev-flow/scripts/choices.py`: what is being built, the agent and its shape, what an agent may do in the interface (only with `ui-sdk`), where the data lives, the tracker, how people sign in
and from what age, the services, the CMS, measurement, the form library, what lets a new feature in, whether the whole project is planned, the stages, how much fits in the first sprint, who can open the site before the launch (only on Vercel: `project-infra-setup` has the question), and Git and the component library, which keep
their own scripts. Each is **answered**, **skipped with a reason**, or **missing**: never silent.

```bash
C=dev-flow/scripts/choices.py
python3 $C list <root>
python3 $C record <root> --choice tracker --answer github --asked "Dove gestiamo il lavoro?" \
  --option github="GitHub (consigliato)" --option linear="Linear" --option jira="Jira" --user-said "<their words>"
python3 $C skip <root> --choice forms --why "no story has a form"
python3 $C recap <root>
python3 $C confirm <root> --user-said "<their words>"
```

- **Record right after the answer**, with the question and the options copied as the user read them, first the value in its own place (`update_meta.py <root> set stack.agent=eve`,
  `meta_tracker.py`, `data_residency.py`), then here. `data_residency.py decide` and `pick` write on this list by themselves. The words quoted answer *that* question: an answer to another card is not a choice.
- **`--option` and `--offered` list what the user was shown, and nothing else.** An answer that was not there is refused, unless the user wrote it themselves: then add
  `--outside "<their words that name it>"`, copied from `--user-said`. The recap says that it was outside the options and asks if it was read right. An "ok" names nothing: ask again.
  It exists for `choices.py`, `ui_library.py` and `data_residency.py pick`. What gives a permission or spends money (Git's protections, jobs, levels, the agents' App) is always asked again, with one exception: the next point.
- **One card with more points and one answer** ("ok tutto") answers each point the user read there. For the agents' App: `agents_app.py decide --card "<the whole card>" --line "<its point>"`, with no
  options made up. Prefer one question at a time: a yes to three things says little about each.
- **This adds no question.** One that the project does not need is skipped, and the reason is about the project ("no account in any story"),
  never about time. One that they had already answered in their own words is not asked again: next point.
- **An answer written before the question** ("voglio un gioco nel browser") is recorded with `--unprompted "<link to the message, or the file with
  their text>"` in place of `--asked` and `--option`, and `--user-said` with the whole sentence, copied. Only when the sentence says it: what you
  deduce ("a game, so probably web") is a question to ask. **It does not count until they confirm it**: the recap puts these first, each with
  its sentence and the other possible answers, and `confirm` wants their names, `--unprompted app,tracker`. One they correct is recorded
  again. Never for where the data lives, which is four questions, nor for a choice opened again; Git is always asked.
  **The component library too**, when the sentence names it: `ui_library.py decide --ui mui --user-said "…" --unprompted "…"`, without `--asked` and `--offered`. Before the boards are
  drawn, say it back in one line ("uso MUI, come hai scritto"): the yes on the recap comes after them, and a library corrected there means drawing them again.
- **A message with no link** (the Claude app): copy it whole, as it is, into `.workflow/_source/<date>-chat.md` and pass that file. The script checks that the words are in it. An id alone is
  refused: the user could not open it from the recap.
- **With the user there, nothing is assumed.** `--assumed` is for a run where nobody can answer.
- **Before the first code, show the whole recap**, in their language, with every `⚠` line, and ask if it is right. Do not shorten it: a script
  cannot tell whether a question was really asked, and the user can. What they correct is recorded again, then `confirm`. A choice changed
  after their yes asks for it again, **for that choice only**: the script that writes it names what falls, and `recap` puts it first, with what still holds in one line each. Tell the user then, not at the next gate.
- **An answer can be opened again by a later one.** Each record keeps the answers it rested on (`given`). When the agent changes, `services`
  and `agent-authority` are asked again; when what is being built changes, `services`, `shape`, `access` and `cms`. Ask with the new fact in
  the question, and record it even if the answer stays the same. Services picked one by one only need the AI provider.

- **An answer that matters and is not on the list** goes in with `--choice "other: <what it decides>"`, with its question like the others: it is in the recap and the
  user confirms it. Only for a choice about the whole product that has no better place; what belongs to one story stays in the PRD.
- **An option that joins two answers** is one option with both keys: `--answer email-code,passkey --option email-code,passkey="Code by email, plus a passkey"`.
- **`--decided-at`** when the answer came earlier than its record. The same answer recorded again in the same words keeps its moment by itself.
- **A project already under way does not need its old conversations read again.** `list` names what is missing with what the project does today. Show
  the user those in one message, each as a question with its options and today's value first, and record what they answer. Go back to a conversation
  only for an answer they say they gave differently.
- **They saw how that project already works and said that it stays** ("Sì, vanno bene tutte"): `choices.py keep <root> --shown tracker=github="Lavoro: su GitHub" --shown cms=none="…"
  --asked "<the whole message>" --user-said "<their words>"`, one `--shown` for each line they read, copied. When that message is already recorded as `other: <name>`, `--from "other: <name>"`
  replaces `--asked` and `--user-said`, and the old record stays. Only on a project born before the list, only for a value in use that was in the message: the script
  refuses a line that is not there, a value the project contradicts, and a choice already asked. Where it has no value to compare (`shape`, `access`, `site-access`, a CMS or a measurement not in `stack`), check the
  line yourself. What was not shown stays missing: ask it. Never for where the data lives, what an agent may do, Git or the component library. The recap says that no alternative was shown, and names them.

**Enforced:** `set-phase` refuses the first phase with code while one is missing, differs from the project's files, or the recap has no yes.
`show_state.py` prints the whole list from the idea on, and once there is code only what a later choice has opened, which stops nothing. A project that began before this list is told and never stopped; the first `record`, `skip` or
`keep` puts it on the list like the others.

### The component library — asked, never defaulted (a gate since 2026-12-19)

The `ui` column above is a **proposal to put in front of the user, never a value to write**. On cpq-platform
the brief restated the "SaaS B2B" bundle (shadcn on Base UI), `prd-from-idea` copied it into `stack.ui`
without listing it among its assumptions, the wireframes were then drawn and approved on ui-agent's
components, and the scaffold installed plain shadcn — with the design lint, the primitives guard and
registry intake all green, because each of them checks that the UI is built from *the chosen library* and
none asked whether it had been chosen.

So, for every web project (`framework: "next"`, or `"monorepo"` with a web side), **before the wireframe
canvas is drawn** — the boards draw that library's primitives:

1. **Show the options** — shadcn/ui (on Base UI, Radix or React Aria), standalone Base UI, MUI, Coss/UI, and
   **a design-system registry** (UI SDK, e.g. `@ui-agent`) when any signal is present. A signal is either
   condition in `prd-from-idea` Q7 **or a library or registry the user's own documents name**:
   `ui_library.py signals <root>` lists every mention in the brief, PROJECT.md, PRD.md, DESIGN.md and the
   screen inventory. Read the mentions back with the question; a component borrowed from a registry for one
   screen (the Knowledge Graph) is a reason to ask whether the whole UI comes from it. **With no signal, the question still ends with**
   "Ne usi un'altra, o un registro di componenti tuo (per esempio `@ui-agent`)? Scrivila": one line, without recommending it. If they name one, record it with `--outside`.
2. **Recommend one, with its reason** — and wait for the answer. A brief that copies the dev-flow default
   bundle is not an answer: it is the default, written down. **If they had already named it themselves**, do not ask again: `--unprompted` (§The list of choices).
3. **Record it with the user's words:** `python3 dev-flow/scripts/ui_library.py decide <root> --ui <choice>
   --offered <every option shown> --asked "<the question>" --user-said "<their words>"` (a registry adds `--registry-namespace`,
   `--registry-url`, `--ui-sdk-version`). It writes `stack.ui` (or `stack.monorepo.web.ui`),
   `stack.ui_registry` and `stack_config.ui_decision` together.

**Enforced:** `wireframes.py approve` refuses a web project without the decision and stamps
`wireframes.ui_library`; `update_meta.py` refuses the first phase with code (`monorepo_initialized` /
`scaffolded`) **and every later phase** without it, or when the stack or the boards' library differ from
it (`ui_library_gate.py`). There is no opt-out: a web UI has a library, and someone chose it.

**Optional agent engine.** As part of the same decision, ask once whether the product needs an **AI agent engine** (an agentic core: tools the model calls, an agent backend, an assistant surface). Default `stack.agent = null`. If yes → set `stack.agent = "eve"` and do the integrations tour right away (`eve-agent/references/integrations-tour.md`). The user can also opt in later on demand — see "Agent engine (eve)" below. This is a scope decision, not a pipeline phase.

**Optional content layer (CMS).** In the same breath, ask once whether the product has **content a non-developer edits and the app only reads** — a catalogue, pages, articles, FAQs, pricing copy. If yes → `stack.cms = "sanity"` (contract §Recommended default libraries), wired later by `module-add cms` (web) or `rn-module-add cms` (mobile): the hosted **Sanity Studio is the admin panel**, so the project builds **no admin CRUD screens and no admin roles in the transactional database** for that content. User-owned data (accounts, orders, bookings) is never CMS content — it stays in `db` behind RLS. Default `null`; the user can opt in later on demand ("add a CMS", "aggiungi un CMS").

**Where the data lives — asked in the same decision, never deferred.** Once the bundle is agreed, ask the four questions in `references/eu-data-sovereignty.md` §The four questions, with the words written there (§The words to ask with): (a) does the product process data of people in the EU? (b) which sensitive categories — identity documents, tax, health, biometrics, minors, financial? (c) do customers or sectors impose residency (public administration, healthcare, finance)? (d) must exposure to the US CLOUD Act be avoided? Record them with `scripts/data_residency.py decide` — it writes `stack.data_residency` (`"eu"` | `"eu-sovereign"` | `"none"`), `compliance.data_categories` and the answers. Then, when residency is not `"none"`, walk the bundle through the reference's service table and **propose, for each service, its EU region and the European alternative** — the user picks; the defaults stay available. Record each pick with `data_residency.py pick`: it also answers `services` on the list of choices. `set-phase scaffolded` refuses an undecided residency; it never refuses a provider. A service with no EU option is **flagged in the sub-processor register with its transfer basis, and the work goes on**.

### The look — it starts from something the user gives, and that is asked first

**Never open with styles you drew yourself.** The first question is what to start from, with these options (leave out only those that make no sense here, and recommend one with its reason):

| Answer (`look-from`) | What the user gives | Who does it |
|---|---|---|
| `figma` | a Figma file | `figma-to-design-md` |
| `images` | screenshots, a mood board, a brand guide | `image-to-design-md` |
| `site` | a site or an app to start from | `url-to-design-md` |
| `refero` | a style picked on Refero, downloaded by them | `url-to-design-md` (`url-to-design-md/references/from-style.md`) |
| `own-file` | a `DESIGN.md` or a design system they already have | nobody: it is copied as it is |
| `preset` | a shadcn preset code | nobody: §shadcn create parameters |
| `described` | nothing: they describe it, or pick among two or three directions **that you show after this answer** | you, by hand |

```bash
python3 dev-flow/scripts/choices.py record <root> --choice look-from --answer site --asked "Da che cosa partiamo per lo stile?" \
  --option site="Un sito che ti piace" --option images="Delle immagini" --option described="Lo descrivi tu" --user-said "<their words>"
```

Then **use that skill**, and move the phase with `set-phase design_extracted --skill <the skill>`: another one's name, or none, is refused.
With `described`, write `DESIGN.md` after the answer, show them the colours, type and a sample screen, wait for the yes and record it:
`choices.py record --choice "other: visual style"`. On an autonomous run: `--assumed` for both, and `> Assumed:` in `DESIGN.md`.
The approval of the wireframe canvas comes later and does not replace it.

### The steps before the code — done, or skipped by the user (a gate since 2026-12-31)

On a real project a search that had covered two channels was marked done, the full market check was left out without a question, the style was drawn by hand, and the
sprints were about to start before the design. The user found each one. So `dev-flow/scripts/steps.py` holds them:

| Step | Done when | Checked before |
|---|---|---|
| `market` | the user said how much of the market to look at (`market-check`) | the PRD |
| `research` | `.workflow/inventory.md` covers every place, or the user accepted what is missing (`gaps`) | the PRD |
| `look` | the starting point was asked, its skill ran, `DESIGN.md` is there | `design_extracted` |
| `wireframes` | every screen drawn and approved | the sprints, the first code |
| `tasks` | `tasks.md` is there, and every screen of the inventory is under a task (`Screens: A1, A2`) | the sprints, the first code |
| `integrations` | with eve: the tour, with the question as the user read it | the sprints, the first code |

```bash
python3 dev-flow/scripts/steps.py list <root>
python3 dev-flow/scripts/steps.py ready <root> --for prd|design|sprints|code
python3 dev-flow/scripts/steps.py skip <root> --step wireframes --why "<why>" --asked "<the question>" \
  --option do="<as shown>" --option skip="<as shown>" --user-said "<their words>"
```

- **To leave one out, ask**, saying what is lost, with both options. `skip` is the only way on such a project, and it writes the older records too. `--step order` is for a
  user who wants the sprints before the design. The recap of the choices shows every step left out.
- **With nobody there** `--assumed`, refused once the user has answered anything in the project.
- **What it cannot know**: whether a page was read, whether a comparison is good, whether a skill was followed or only named. It checks what is on disk and what was
  declared. A false record is still possible: it is no longer an oversight, and the user can open the report and the recap.
- **A project that began before this**, or an app already built when `.workflow/` was created, is told by `show_state.py` and never stopped. Tell the user what was never done, and let them say.
- **On Linear and Jira** no script creates the issues, so nothing stops you there: run `ready --for sprints` before Setup. On GitHub `github_sync.py` runs it by itself.

### How the project uses Git — git-flow or free, asked before the scaffold (a gate since 2026-12-26)

Every project, any stack. `prd-from-idea` asks it next to the tracker; if it was not asked there, ask it here, once,
with `AskUserQuestion`:

> **Come lavoriamo su Git: Git flow o liberi?**
> - **Git flow, le protezioni le attivi tu**: `main` è solo produzione, il lavoro si raccoglie su `develop` con le pull
>   request, release e hotfix hanno la loro strada. Appena il controllo è installato rendo `develop` il ramo predefinito
>   e accendo su GitHub le regole che bloccano push diretti e merge senza controlli verdi e la cancellazione dei rami
>   già uniti, senza chiederti altro.
> - **Git flow, le protezioni le attivo io**: lo stesso, ma l'ultimo passo resta a te: ti do il comando pronto.
> - **Liberi**: nessuna regola imposta. Un branch per attività e pull request su `main`, come sempre. Su GitHub accendo
>   solo la cancellazione dei rami già uniti.

Put the recommended one first, with its reason in the description. **Git flow** when the brief shows versioned
releases, store releases, client acceptance before going live, more than one version supported, or several people or
agents working at once. **Free** for a web app published at every merge, a prototype, a solo project: the author of
git-flow gives the same advice (`git-flow/references/model.md`).

**Assume the repository is private** unless the project says otherwise. There GitHub enforces the rules only on a paid
plan (`git-flow/references/enforcement.md` §Which plan). When the repository exists, `gitflow.py enforceable` tells;
otherwise assume the free plan. Then offer **one** Git flow option, with this in its description: "GitHub non blocca:
restano i controlli, gli hook e gli agenti che non uniscono senza verde", and record `--protections agent`: what is left to
turn on is free and the agent's. Never propose a paid plan. The two options above are for a repository GitHub can enforce.

Between the two Git flow options, put the first ahead when the agents already work with the user's own GitHub account
(they are admins anyway), the second when agents have an identity without admin rights, which is the safer setup.

Record it: `python3 dev-flow/scripts/git_flow.py decide <root> --model git-flow|free --user-said "<their words>"
--asked "<the question>" --option git-flow="<as shown>" --option free="<as shown>"` (one `--option` for each shown, both Git flow ones too), with
`--protections agent|user` for git-flow, which is refused without it. **The protections are never a second question**:
what the answer lets an agent do, and what it does not, is in `git-flow/references/enforcement.md` §The user's yes.
**Neither are the repository's settings**: the same yes covers them, and `git_flow.py repo <root> --repo <owner/name>
--apply` sets them the moment the repository exists, whoever created it (`git-flow/SKILL.md` §The repository's settings).
`show_state.py` names the step until that command has read them back.
**Nor who merges**: with git-flow the agent merges ordinary work into `develop` when it is green, and asks in chat for
money, personal data, the database, product rules and releases (`git-flow/SKILL.md` §Who merges). Say it with the option. A project that chose git-flow
earlier is asked once: `git_flow.py protections <root> --by agent|user --user-said "<their words>" --asked "<the question>" --option agent="…" --option user="…"`.
It writes `stack_config.git_flow`. In an autonomous run take **free** with `--assumed "<why>"` and list it among the
assumptions; git-flow is never assumed.

**Enforced:** `update_meta.py` refuses the first phase with code (`monorepo_initialized` / `scaffolded`) without the
choice, and, when it is git-flow, refuses `page_generated` and later until the gate is installed: run the `git-flow` skill's setup
as soon as the repository exists, at the latest right after the scaffold is committed. Before it only documents can be merged (`git-flow/SKILL.md` §Step 2). A project scaffolded before this question existed is not
stopped; it can choose later by asking for git-flow. Going from free to git-flow is one command and one pull request;
the way back is a reviewed pull request.

### Topology policy — app first, monorepo next, agent-only for the rare case

⚠️ **At init, if the shape is not specified, ASK. Do not derive it.** This is a blocking question,
not a default to apply quietly: the answer changes the directory layout, every command the user will
type, and how much scaffolding stands between them and the first line of product code. Deriving it —
"two roles, so two agents, so a monorepo" — reaches an answer without ever asking what the second
consumer is, which is the only question that decides it.

The question is short and it is one question, not six:

> Is this one app, or does the agent have a life of its own — its own deploy cadence, channels beyond
> the web UI, or a second consumer that shares its types? If there is no second consumer, it is one app.

Then say the shape out loud, with its reason, and let the user correct it before anything is
scaffolded. Getting this wrong is cheap to fix on day one and expensive on day ten.

When an agent is in scope, **three shapes are possible and the project decides which**. Propose in this order, and say which one you are proposing and why:

| Shape | `stack` | Choose it when |
|---|---|---|
| **1 · Single web app** *(default)* | `framework: "next"`, `agent: "eve"` (agent inside the app) | The product **is** the interface. One deploy, no workspace overhead — the ordinary case, and where a frontend developer does their actual work. |
| **1b · One app in a monorepo** | `framework: "monorepo"`, `monorepo.topology: "web-agent-inapp"`, `agent: "eve"` → `apps/web/agent/` | Still one app and one agent inside it, **but** the product needs domain packages whose boundaries must hold — a services facade the agent goes through, a db package nothing else touches, capability packages. The monorepo is for the packages, not for a second app; `boundaries.json` makes the table enforceable (`monorepo-bootstrap/references/boundaries.md`). |
| **2 · Monorepo** | `framework: "monorepo"`, `agent: "eve"` → `apps/web` + `apps/agent` | The agent has a life of its own — its own deploy cadence, channels beyond the web UI, or a second consumer (mobile, a second app) that must share types/tokens. |
| **3 · Agent only** | `framework: "agent"`, `agent: "eve"`, no web app | Every surface is somewhere else — Slack, email, GitHub, Linear — and **nothing needs rendering**. Vercel Labs' `kody-eve-template` is this shape. |

**The house default is 1, then 2.** 1b is 1 with enforced package boundaries: choose it when the boundaries are a requirement, not a preference. Reach for 3 only when the product genuinely has no UI, not because the agent feels architecturally tidy on its own.

**Don't fossilise the choice** — it follows the product, not a habit. Two directions matter:
- A single app **can become** a monorepo later: that is `monorepo-bootstrap`'s job, and moving `agent/` into `apps/agent/` is a directory move, not a rewrite. Starting at 1 does not cost you 2.
- Choosing 2 up front costs workspace overhead on every command for a second app that may never ship. Ask what the *second* consumer is; if there is no answer, it is 1.
- **A component registry is not a second consumer.** A UI SDK design-system registry (`stack.ui_registry`) installs into a single app as it does into `packages/ui` — both measured, `design-md-to-app/references/ui-sdk-registry.md` — so it never moves a project from 1 to 1b or 2.

Say the shape out loud when you propose the stack — "single Next.js app with the agent inside it" is a different project from "monorepo with two deploys", and the user should be agreeing to one of them, not discovering it at scaffold time.

### shadcn create parameters (only when `ui = "shadcn"`)

shadcn CLI v4 scaffolds via `shadcn create`/`init` with several parameters (the same ones the <https://ui.shadcn.com/create> wizard asks). When `stack.ui = "shadcn"`, capture them into `meta.json#stack` so `design-md-to-app` can pass them to the CLI.

**First, offer the preset path.** Ask once: *"Hai un preset shadcn da ui.shadcn.com/create? (incolla il codice, es. `b5owWMfJ8l`)"*. A preset packs the whole shadcn visual system — style, base color, theme, icons, fonts, radius — into one code, made to hand off to agents.
- **If yes** → set `stack.shadcn_preset = <code>`. The preset owns the visual layer: **don't** ask base color / theme / icons, and the scaffold will pass `--preset` and skip the DESIGN.md token install for visuals. Still ask `ui_base` (the preset may not encode Radix-vs-Base-UI). You can `shadcn preset decode <code>` to show the user what it contains.
- **If no** → DESIGN.md-first path with the hybrid asking below.

**Hybrid policy (no-preset path): explicitly ask only the parameters that matter and that DESIGN.md does NOT own; leave the visual ones to DESIGN.md without asking.**

| Parameter | Stack key | Ask? | Values / default |
|---|---|---|---|
| **Primitive base** | `ui_base` | **ASK** | `base` (default — Base UI, shadcn's default since 2026-07) \| `radix` \| `aria` (React Aria). DESIGN.md does NOT override it. |
| Icon library | `icon_library` | **ASK** | lucide (default) \| radix-icons \| tabler \| hugeicons \| phosphor — and note the shadcn **style** sets it: `maia`/`mira` → hugeicons, `lyra` → phosphor |
| RTL | `rtl` | **ASK only if i18n/RTL relevant** | `false` (default) |
| Template / framework | (uses `stack.framework`) | already chosen | `next` — the only web framework dev-flow's skills accept (shadcn also offers vite, start, react-router, laravel and astro templates; a project on one of those is outside dev-flow's web family) |
| Base color | `base_color` | **don't ask** — DESIGN.md owns it | scaffold default `neutral`; DESIGN.md tokens are the real palette |
| Starting theme | `ui_theme` | **don't ask** — DESIGN.md owns it | default `null`; DESIGN.md tokens override |
| CSS variables | `css_variables` | **don't ask** | stays `true` (required for token theming) |
| Monorepo | (uses `stack.framework="monorepo"`) | already chosen | — |

So in practice you ask **two** things (plus RTL only when relevant): *"shadcn su Base UI (default), Radix o React Aria?"* (`ui_base`) and *"icone: lucide o altro?"* (`icon_library`). Don't prompt for base color / theme — those come from the DESIGN.md tokens; setting `css_variables=true` silently. Record the answers in `meta.json#stack`; `base_color` defaults to `neutral` and `ui_theme` to `null` for the initial scaffold.

Just before scaffolding, `design-md-to-app` prints a **recap of the full resolved shadcn create config and asks for confirmation** (its Step 4 confirmation gate) — including the values derived from DESIGN.md — so nothing is scaffolded on assumed config. `scripts/scaffold_config.py <root>` prints it, and the user's yes is recorded with `choices.py record --choice scaffold`, with the values they saw. It comes after the recap of the choices and does not reopen it; `set-phase scaffolded` refuses without it.

> `ui = "base-ui"` (standalone Base UI, no shadcn CLI) is a **different** choice from `ui = "shadcn"` + `ui_base = "base"`. The latter keeps shadcn's component set + blocks on Base UI primitives and is usually preferable; pick standalone Base UI only when the user explicitly wants no shadcn CLI. See `design-md-to-app/references/library-choice.md`.

**`ui = "coss"` (Coss/UI — the Cal.com design system).** A fourth UI choice inside the shadcn/Base-UI family: Coss/UI is installed through the shadcn CLI's `@coss/*` registry, is built on Base UI, and ships CSS-variable tokens **with the same names as shadcn/ui**, so the DESIGN.md → tokens pipeline works unchanged. When the user picks Coss (`stack.ui = "coss"`, implies `ui_base = "base"`), route to the **`coss-ui`** skill, which owns the Coss-specific install/add and token reconciliation; `design-md-to-app` still owns the generic scaffold. It is a deliberate choice with two caveats — **Tailwind CSS v4 required** and a **mixed MIT/AGPLv3 license** — so don't default to it; offer it when the user wants the Cal.com aesthetic/DX or an AI-first Base-UI kit. See `coss-ui/SKILL.md`.

For mobile profiles (`framework: "expo-rn"`), see `references/stack-expo-rn.md` for the canonical wiring; the actual modules are wired by `rn-module-add` after `rn-bootstrap` scaffolds.

## When the user leaves the choice to you

"Fai tu", "decidi tu", "come preferisci" is an answer, and a different one from silence. **It is not a yes to an option, and it is not an
assumption**: the user knows that you chose. Take the option you recommended, say in one line which and why, go on, and record both halves:

- `ui_library.py decide` and `git_flow.py decide`: `--user-said "<their words>" --delegated "<why this one>"`, with the question and options as always. With git-flow, who turns the
  protections on is still theirs to say: it gives access away. `--protections user` until they do. The words
  quoted must answer *that* question, not the choice of git-flow.
- `choices.py record`: the same `--delegated`. The recap shows it to them again.
- In the PRD: `> Delegated: <choice> — because <why> (the user, <date>: "<their words>")`, where the choice is, not in a list at the end.
- A later choice is asked again: one "fai tu" covers the question it answers, unless they say that it covers the rest.

Never delegated by a general "fai tu": spending, a new account, what goes public, a legal text, deleting data. Ask that one by name.
