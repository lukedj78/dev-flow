# eve — published security advisories and what to do

**Floor: eve `1.34.0`** (2027-01-01). Below it, the project is open to at least one published advisory. The number lives in
`scripts/eve_security.py`; `check_eve_state.py` and dev-flow's `show_state.py` compare the project with it and say so first.

```bash
python3 scripts/eve_security.py <project-root>     # lockfile, every package.json, stack_config.eve_version
```

Do not wait for `pnpm audit`: on 2027-01-01 npm's advisory service returned nothing for eve 0.64.0 – 1.33.0, two weeks after the
first critical advisory. Read <https://github.com/vercel/eve/security/advisories> when you sweep eve.

## Who is concerned (the six pages read on 2027-01-01)

| Advisory | Severity | Versions | Fixed in | Concerns the project when |
|---|---|---|---|---|
| [GHSA-m5mm-pvjp-746j](https://github.com/vercel/eve/security/advisories/GHSA-m5mm-pvjp-746j) — remote code execution | **Critical** 9.8 | ≥ 0.11.9 < 1.11.0 | 1.11.0 | on Vercel 0.27.7 – 1.10.0 with the Workflow handler public; self-hosted with the **Postgres** world, or a custom one that accepts unauthenticated deliveries |
| [GHSA-jhmh-wq24-gp3p](https://github.com/vercel/eve/security/advisories/GHSA-jhmh-wq24-gp3p) — remote code execution | **Critical** 9.3 | ≥ 0.7.0 < 0.83.0 | 0.83.0 | self-hosted (`eve start`) with the **local** world, the default, and `/.well-known/workflow/v1/flow` reachable |
| [GHSA-m5vp-q3xq-jp2r](https://github.com/vercel/eve/security/advisories/GHSA-m5vp-q3xq-jp2r) — anyone can start workflows and schedules | High 7.5 | ≥ 0.11.9 < 1.34.0 | 1.32.0 on Vercel, **1.34.0** self-hosted | on Vercel 0.27.7 – 1.31.x, public without Deployment Protection; self-hosted with **Postgres** or a custom world |
| [GHSA-7pxx-66m4-vx7f](https://github.com/vercel/eve/security/advisories/GHSA-7pxx-66m4-vx7f) — commands through `git__gh` | Moderate 6.8 | ≥ 0.66.0 < 1.34.0 | **1.34.0** | it mounts the git extension (`code` before 0.76) **with GitHub credentials** |
| [GHSA-p6jp-67cr-m7rg](https://github.com/vercel/eve/security/advisories/GHSA-p6jp-67cr-m7rg) — too much access after checkout | Moderate 6.8 | ≥ 0.11.0 < 1.34.0 | **1.34.0** | it uses `eve/channels/github` with the automatic checkout; the local sandbox skips it |
| [GHSA-gcff-c5fw-v576](https://github.com/vercel/eve/security/advisories/GHSA-gcff-c5fw-v576) — the proxy leaves `/eve/v1` | Moderate 5.3 | ≥ 0.11.0 < 1.34.0 | **1.34.0** | a framework adapter routes the requests: **`withEve()` from `eve/next`**, Nuxt, Vite, SvelteKit. Vercel Services without an adapter is not affected |

`eve dev` is not affected by the three on Workflow. Vercel says it has added protections on its platform for the first and the third, and still recommends 1.34.0
and a new deploy.

## What to do

1. **Tell the user**, with the rows that concern this project. Update even when none does: the floor costs less than re-deciding at every change.
2. **Set the exact version** in every `package.json` that has eve and in `stack_config.eve_version`, install, and run the script again: a lockfile can keep a second, older copy.
   On pnpm 11 a version less than a day old is held back: `minimumReleaseAgeExclude`, `eve-scaffold.md` §1.
3. **Self-hosted on Postgres:** `@workflow/world-postgres` exactly **5.9.0** (eve 1.34.0 accepts `>=5.5.0 <5.10.0`; npm's `latest` is 5.10.0, which is outside), then `bootstrap`.
4. **Live sessions.** Self-hosted, another eve version leaves them unable to resume (`eve-concepts.md` §Self-hosting). Say what will be lost and let the user pick
   the moment; on Vercel they continue on their own deployment.
5. **Build, deploy.** The fix is in the built server: an updated `package.json` with the old deploy still online fixes nothing. Old deployments still reachable at
   their own URL are old eve too.
6. **Check from outside:** `curl -i -X POST https://<app>/.well-known/workflow/v1/flow -H 'content-type: application/json' -d '{}'`.
   Expected: **401** `QUEUE_AUTH_REFUSED` on the local world (measured on 1.34.0, `eve start`, 2027-01-01), **404** on Postgres (eve's docs, not measured). Anything that is accepted is a finding.
7. **If the critical ones concerned a deployment that was public**, whoever got in could read the process's environment: propose rotating its keys. The advisory on Vercel
   reports no malicious use found there; for a self-hosted one nobody has looked.

**Cannot update today?** Block `/.well-known/workflow/v1/flow` at the edge. On Postgres the queued work runs inside the process (eve 1.34.0 docs; on an older version, try one durable wait after the block); on the local world with
`WORKFLOW_LOCAL_BASE_URL` set to the public origin it stops durable work. Turn off the GitHub channel's automatic checkout. Never set `WORKFLOW_QUEUE_AUTH=off`.

## Which workflow paths to expose, self-hosted

| World | Forward | Never |
|---|---|---|
| Local (default) | `/eve/` and `/.well-known/workflow/` | `WORKFLOW_QUEUE_AUTH=off` |
| Postgres | `/eve/`, plus `/.well-known/workflow/v1/webhook/` only if the agent calls `createWebhook()` | `/.well-known/workflow/v1/flow`, `/internal/` |

Source: eve 1.34.0, `docs/guides/deployment/self-hosting/index.md` §Configure proxy routes, `workflow-worlds.md`, `postgres-multi-deployment.md`.

## Raising the floor

Change `FLOOR`, `READ_ON` and, if a new one is critical, `CRITICAL_BELOW` in `dev-flow/scripts/eve_security.py`, copy the file to `eve-agent/scripts/`, add the row here.
