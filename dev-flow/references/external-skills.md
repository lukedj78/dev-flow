# Policy — External skills — suggest, never install

dev-flow ships its skills free. It is also allowed to **mention that
somebody else's skill exists** when a project reaches a point where one would
help — the way a colleague tells you which tool down the hall does the thing you
just asked for.

`references/external-skills.md` holds the list: what each one does, the single
moment in a project when it is worth raising, what it costs, and what dev-flow
already does for free instead.

Four rules keep this from turning dev-flow into a paid product:

1. **Suggest; the user installs.** Never run `npx skills add` on their behalf,
   never add one to `install.sh`, never let a dev-flow skill import or require one.
2. **Say the price in the same breath**, before the user goes anywhere near a
   signup page. A payment step must never arrive as a surprise.
3. **Name the free path we already have**, and let the user choose. The suggestion
   is an option, not a recommendation.
4. **Only when the work reaches it** — never as a menu of possibilities at kickoff.

Nothing in that file is a dependency: delete every row and dev-flow does exactly
what it did before.

Moved out of `dev-flow/SKILL.md` on 2026-10-17 to cut the router's every-turn cost; SKILL.md keeps an
index line pointing here. The text is unchanged.

---

# External skills — what dev-flow can point you at, and never installs

dev-flow ships its skills free and offline-capable. It is also allowed to
**tell you that somebody else's skill exists** when your project reaches a point
where one would help.

That is all this file is: a short list of third-party agent skills, what each one
is for, and the one moment in a dev-flow project when mentioning it is useful.

## The rules, so this never turns dev-flow into a paid product

1. **dev-flow suggests. The user installs.** Never run an install command for one
   of these on the user's behalf, never add one to `install.sh`, never make a
   dev-flow skill import or require one.
2. **Say the price in the same breath.** If a skill needs a paid account, the
   suggestion states what it costs *before* the user goes anywhere near a signup
   page. A payment step must never arrive as a surprise.
3. **Name what dev-flow already does for free.** Every row below has a "what we do
   instead" column. If the free path covers the need, say so and let the user
   decide — the suggestion is an option, not a recommendation.
4. **Only when the project actually asks.** These come up when the work reaches
   them, not in a menu of possibilities at kickoff.
5. **Nothing here is a dependency.** Remove every row and dev-flow still does
   everything it did before.

## The list

| Skill | What it does | When to mention it | Cost | What dev-flow does instead |
|---|---|---|---|---|
| [`sleekdotdesign/agent-skills`](https://github.com/sleekdotdesign/agent-skills) — `sleek-design-mobile-apps` | Designs mobile screens through [sleek.design](https://sleek.design)'s API and returns them rendered, with HTML / React Native / SwiftUI implementation notes | A mobile project (`stack.framework = "expo-rn"`) at `prd_drafted` → `design_extracted`, when the user has **no** design and does not want to write a DESIGN.md by hand | Free trial ≈ one design run; sustained use needs Pro, **$49.99/mo** ($30/mo billed yearly) | `design-md-to-app`'s DESIGN.md path: extract a style from a reference (e.g. [styles.refero.design](https://styles.refero.design)) or write the block by hand, then materialise it. Free, and the tokens stay in the repo. |
| [`rorkai/app-store-connect-cli-skills`](https://github.com/rorkai/app-store-connect-cli-skills) — **26** skills over the `asc` CLI (25 on 2026-09-06; re-counted 2026-11-05 from the tree, MIT, ★1,124, pushed the same day) | Drives the App Store Connect API from the terminal: release flow, TestFlight orchestration, metadata and screenshot sync, crash triage, submission health, signing, ASO audit, RevenueCat catalog sync. Installed by the CLI itself (`asc install-skills`), which pins a reviewed commit, verifies every file and rolls back on failure — `git` only, no Node or npx | A mobile project at `feature_complete` → `deployed` that is going to the **App Store**, when the release is repeated often enough that the dashboard is the bottleneck — or the moment someone wants TestFlight crashes and tester feedback as text an agent can read | **Free** — CLI and skills both MIT. Costs an App Store Connect API key (`.p8`), which is a production credential. Telemetry is on by default and honours `DO_NOT_TRACK=1` (checked 2026-09-06) | `rn-eas-deploy` ships the release without it: EAS builds and submits the artifact, and the human finishes in the dashboard. That path stays documented and stays the default. What dev-flow has no free equivalent for is the read side — review blockers, TestFlight crashes, metadata and screenshot upload — and `rn-eas-deploy/references/asc-cli.md` says so, plus who may run what |
| [`mattpocock/skills`](https://github.com/mattpocock/skills) — `resolving-merge-conflicts` ⚠️ **ARCHIVED upstream, re-checked 2026-11-05**: removed from the plugin at v1.3.0, *"nothing replaces it"*, and the text moved from `skills/engineering/…/SKILL.md` (now 404) to `docs/engineering/resolving-merge-conflicts.md`. The repo itself is very much alive — **314,818 stars, 39 skills, pushed 2026-11-05** — so this is a deliberate retirement, not abandonment: their stated reason is that the models got good enough, which their own FAQ had predicted. Our `merge-conflicts.md` keeps the method and says why. | Resolves an in-progress merge/rebase hunk by hunk from each side's **primary sources** (commits, PRs, issues), keeps both intents where compatible, names what it dropped, runs the repo's checks, finishes the operation | A merge or rebase stops on conflicts — typically when parallel sessions or worktrees land back | **Free** — MIT, no account, no network beyond git (read 2026-09-15) | `references/merge-conflicts.md` covers what the skill cannot know about a dev-flow project — derived files to regenerate, `meta.json` by field, the gates to rerun — and overrides its last step: stage by name, commit only a merge the user asked for. It does not restate the method |
| [`Rizzo-AI-Academy/rizzo-flow`](https://github.com/Rizzo-AI-Academy/rizzo-flow) — `skills/rizzo-flow` | Drives **Rizzo Flow**, a local decision engine with a Jev/TypeSafe-compatible HTTP API: typed answers (yes-no, one of ≤ 26 options, a score, a number with anchors) with probabilities and zero generated tokens, ≈ 50 ms each on a local GPU. The skill carries the parts that matter — when *not* to use it, how to write the questions, and how to read uncalibrated probabilities. | A project that must classify, route or triage text **without sending it outside its perimeter** (professional secrecy, special-category data, an `eu-sovereign` residency decision), or that wants the same typed decisions free in dev, CI and evals. Read `eve-agent/references/eve-patterns.md` §13 first: it owns the choice between this and hosted Jev, and the wiring. | Free — Apache-2.0, weights included. The cost is the hardware: an always-on EU GPU (Scaleway `L4-1-24G` ≈ €575/month, verified 2026-09-26) or your own machine. Vercel has no GPU, so it is always a separate service. | Nothing: dev-flow has no local decision engine. The hosted path is Jev through AI Gateway (`eve-patterns.md` §13), which costs $0.042 per million input tokens and sends the text to a US-hosted service. |
| [Skillry](https://skillry.dev) — a marketplace, not a repository | Sells **design-led agent skills** that produce finished artefacts: hero sections and landing pages, slide decks, short videos, OG images. Each is source plus a stated visual contract (palette, type scale, radius, motion timings) and a `/skill-name` prompt; the page claims the skill reads your repo first and ports the block into your conventions. | **Almost never inside a dev-flow app.** Their own product pages say it: *"Not for: teams already running a mature design system — this palette and type scale will fight yours."* That is golden rule 3 stated by the seller. The honest fit is an artefact **outside** the product codebase — a pitch deck, an OG image, a launch film — where there is no `components/ui/` to contradict. | Free tier (ZIP download, no card). Premium **$9.99/month, $79/year, or $169 one-time** at the current founding price. ⚠️ Licence: a limited, non-transferable right to *install and use* for personal or internal business work — you may sell the **output**, but you may **not redistribute the skill package**, so it must never be committed into a repository you hand to a client. | For UI inside a project: `design-md-to-app` + the DESIGN.md tokens, which is the point — one system, not a second palette per block. For a deck or a video, nothing here competes; that is why the row exists. |
| [`Leonxlnx/taste-skill`](https://github.com/Leonxlnx/taste-skill) — `design-taste-frontend` (v2.1.1, read 2026-10-19) | Art direction for a public page: a script deals three of twenty directions distilled from 247 award-gallery sites, the agent builds with real archive pictures (credited), a headless-Chrome inspector fails the page on its house rules, and a screenshot critique loop fixes the top three problems, up to three rounds. App screens have their own run | A **standalone marketing site with no DESIGN.md, no Figma and no shadcn preset**, whose owner asks for award-level art direction — the one case where dev-flow has no look to start from. Never on a project that has a design source | Free (MIT). Its README: **30–45 minutes and a few hundred thousand tokens per build**; Node 22+, an installed Chrome, network for pictures and fonts. Say also: its page rules fail stock shadcn primitives (borders, `Separator`, the Card's shadow, ~10px radius), its type and colour live outside the shadcn/Tailwind scale, it has no i18n and an English-only copy lint, its own blind test scored at or below the no-skill baseline in 4 of 5 rounds (judged by a model), and its inspector serves the working directory when given a file — point it at the dev server's URL | `image-to-design-md` / `figma-to-design-md` for the look; `wireframe-canvas`'s **page argument** (its inventory, idea sentence and competitor test, adapted from it); `design-md-to-app`'s anti-slop rules 3, 5, 12, 13 (adapted from it); `app-verification`'s render probe (overflow, headings, reduced motion — its inspector's idea, our rules) |
| [`echris6/motion-video-kit`](https://github.com/echris6/motion-video-kit) — `business-motion-film` | Plans, builds and quality-checks a 15–40s commercial: motion grammar distilled from 28 launch films, a **Gauntlet** loop where the builder never grades its own render (a fresh critic sees only the render, the brief and the references; the next critic verifies the previous list item by item, and a ledger records finding → change → measured before/after), measured ship gates, audio rules, deterministic Three.js and a business-offer playbook. 11 references, 7 scripts, 2 templates | A video artefact **outside** a product codebase — a launch film, a sample reel, an explainer — when there is a render to judge and nobody independent to judge it. Never while building an app | **Free** — MIT on text, scripts and templates (read 2026-09-30). It recommends HyperFrames (HeyGen) as renderer, a paid third-party account; the principles are renderer-agnostic. Its market prices are a September 2026 snapshot the author says to re-verify. `skill-review`: one finding (K8 — no `license:` in the frontmatter, though the repo is MIT) | Nothing: dev-flow builds apps, not films. Two things were taken rather than referred to. Its determinism rule — *"every animated state is a pure function of timeline time"* — is the one `~/projects/video` already enforces in its Remotion tests, arrived at independently. And its measured bar was checked against that project: **loudness is already stronger there** (a two-pass `loudnorm` to −16 LUFS / −1.5 dBTP, re-measured on the finished Master, not just reported), black runs are a QA check already, and the **only real gap was held non-black frames** — see that repo's `docs/held-frames-gap.md`. The verticals, price anchors and pilot offers are another business's playbook and stay there |
| [`aidenybai/tla-ts`](https://github.com/aidenybai/tla-ts) — `tla` (read 2026-12-29 at `tla@0.0.35`, MIT) | Drives [TLA-ts](https://tla-ts.com): reads the code, writes a `[name].tla.ts` model or a `.tla` spec, runs `npx tla`, and explains each counterexample step by step; its honesty rules — never weaken an invariant or narrow a type to make a run pass, a constraint is not a property — are the right ones. Optionally draws the explored states as a statechart (`chart.html`, Mermaid, `report.md`) through a bundled `statechart.ts` | When a project models **more than the two flows** `write-tests/references/state-models.md` already ships (webhook, offline outbox) — a liveness question (`TLA.always`, `TLA.fair`: calls since 0.0.3x, no longer `@eventually` / `@fair` tags), a `.tla` spec, or a statechart to show a client how a flow can go wrong | **Free** — MIT, no account. It fetches `tla-ts.com/llms.txt` on every use and runs `npx tla` unpinned (pin the package in the project). `skill-review` by hand: no `license:` in the frontmatter (K8), no `allowed-tools`, no data sent anywhere but the docs fetch | `write-tests/references/state-models.md`: when a model is worth writing in a dev-flow project, the two proved models, how to read a passing run, and the optional CI step. The mechanics of TLA-ts are this skill's and the upstream docs' |

Install, when the user wants one:

```bash
npx skills add <owner>/<repo>
```

That is the [`skills`](https://www.npmjs.com/package/skills) CLI (the open agent-skills
ecosystem, vercel-labs/skills, MIT). It writes the canonical copy to `.agents/skills/` in the
working directory and symlinks each agent's directory at it. Verified at `skills@1.7.0`
(2026-09-30; `1.5.23` on 2026-09-15), and still so at `skills@1.13.1`, installed and run 2026-12-29
(Node ≥ 22.20).

**New since 1.7.0, read from 1.11.0's `README.md` and `docs/commands.md`:** project installs are
recorded in a committed **`skills-lock.json` (version 2)** with a `computedHash` per skill — a SHA-256
over every installed file (paths sorted by UTF-8 bytes, CRLF→LF in text files) — and `skills list` /
`skills check` mark a skill `modified` when its files no longer match, while `skills install
--frozen-lockfile` restores from the lock in CI. That **detects drift after install**; it does not
review anything, and `skills add` / `skills update` still take whatever the source serves today. So
the review below stays the gate, and `registry-lock.json`'s `tree_sha256` stays our record; the two
hashes are computed differently and are not interchangeable.

**New in 1.13 (read 2026-12-29), and worth setting:** `npx skills config set -g git.minimumAge 10080`
refuses a Git source whose commit is younger than seven days, and also asks GitHub that its signature was
verified that long ago. It is off by default, lives only in the user's global config, and does not cover
local paths, npm packages or well-known catalogs. It buys time for a poisoned commit to be noticed; it
says nothing about whether a skill is safe.

### Review it, and pin what landed

A skill is not a dependency: it is **instructions the agent obeys**, and `skills add` fetches
whatever the source serves today, with no version to pin and no diff on the next update. Rule 1
above is now enforced rather than asserted — `registry-intake`'s PreToolUse hook **denies every
agent-run `npx skills add`, `skills update` and `gh skill install`** — and the same skill reviews
and records the text:

```bash
S=registry-intake/scripts/registry_intake.py; T=registry-intake/scripts/skill_scan.py
python3 $T fetch  <owner/repo> --skill <name>         # a copy outside the project, at one commit
python3 $S skill-review <root> <folder>               # our rules
python3 $T prompt <folder>                            # for a separate agent with no tools; save its answer
python3 $T record <root> <folder> --read answer.json --source <owner/repo> --commit <sha>   # + Nvidia's SkillSpector
# …the user installs the checked copy: npx skills add <folder> --copy
python3 $S skill-approve <root> <name> --by <you>     # refused if the files are not the ones checked
python3 $S check         <root>                       # says if the text moved, or nobody reviewed it
```

An update goes through the same steps. A clean result does not prove that a skill is safe.

The review reports what the rows above are checked by hand for: an unrestricted `allowed-tools`,
an install piped into a shell, a skill that asks the agent to save itself, instructions to act
without asking, a rule that contradicts one of ours, an endpoint it will send data to, a source
with no version, a missing licence. See `registry-intake/references/third-party-skills.md` for
what each finding means and for the limits — chiefly that a skill installed globally into
`~/.claude/skills` is outside every project and outside every lock.

## Adding a row

Before adding one, check it earns its place:

- It does something **no dev-flow skill does**. An external skill that duplicates
  `design-md-to-app` or `rn-bootstrap` is not an option, it is a fork.
- You have **read its SKILL.md**, not just its README — including what it sends
  where, and which host it talks to. `skill-review` is the checklist for that reading;
  it does not replace it.
- Its licence and its price are **stated as facts you checked**, with the date.
- The "what dev-flow does instead" column is filled in honestly. If dev-flow has
  no free equivalent, say that plainly too — that is the strongest reason for a
  row to exist.

## What this is not

Not a plugin system, not a registry, not a tier of skill. dev-flow does not load,
validate, version or update anything listed here. It knows these exist, the way a
good colleague knows which tool down the hall does the thing you just asked about.
