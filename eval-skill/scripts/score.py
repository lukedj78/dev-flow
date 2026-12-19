# Ported from sorrycc/skills (skills/eval-skill, commit 46dcafc), Copyright (c) 2026 sorrycc, MIT.
# License text and what dev-flow changed: ../references/upstream.md
"""usage: score.py <eval-dir> [--set heldout] [--notes ARM] [--pairs CONTROL ARM]

Default: one row per arm with each judge's 0-100 score, the judge gap, the paired
difference from control over tasks with a 95% CI, a verdict, pass^k on the gates,
words and output tokens, and per-criterion means. Then judge disagreements, length
bias, and missing cells. A trial with no output scores 0 and fails its gates
(intention-to-treat); a missing judgment is skipped and listed so a rerun can fill it.
A win needs a CI above zero and a gain larger than the A/A arm's (aa.md) gap.
--notes prints every judge note for an arm.
--pairs writes pairs.md (blind A/B per task, rep 1) and pairs-key.txt for a human read.
"""
import collections, glob, json, os, random, re, statistics as st, sys

D = sys.argv[1].rstrip("/")
arg = lambda f, n=1: sys.argv[sys.argv.index(f) + 1:][:n] if f in sys.argv else None
SET = (arg("--set") or ["tasks"])[0]
O = f"{D}/out/{SET}"
rubric = open(f"{D}/rubric.md").read()
W = {k: int(w) for k, w in re.findall(r"^- (\w+) \(w(\d+)\)", rubric, re.M)}
G = re.findall(r"^- (\w+) \(gate\)", rubric, re.M)
tasks = [l for l in open(f"{D}/{SET}.txt").read().splitlines() if l.strip()]
judges = [l.strip().replace(":", "_") for l in open(f"{D}/judges.txt") if l.strip()]
mean = lambda xs: st.mean(xs) if xs else float("nan")
T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 15: 2.13, 20: 2.09, 30: 2.04}

gen = {os.path.basename(f)[:-4] for f in glob.glob(f"{O}/gen/*.txt")}
# Arms and reps come from every attempted cell (run.sh leaves a .json even when the generation
# failed), not only the finished ones: an arm whose every trial failed must show up scored 0, not
# vanish from the table. (dev-flow change; upstream read them from the .txt files.)
tried = gen | {os.path.basename(f)[:-5] for f in glob.glob(f"{O}/gen/*.json")}
arms = sorted({b.rsplit(".", 2)[0] for b in tried})
reps = max((int(b.rsplit(".r", 1)[1]) for b in tried), default=0)
cells = [f"{v}.t{t}.r{r}" for v in arms for t in range(1, len(tasks) + 1) for r in range(1, reps + 1)]
read = lambda b, ext: open(f"{O}/gen/{b}.{ext}").read() if os.path.exists(f"{O}/gen/{b}.{ext}") else ""

J = {}  # (judge, base) -> parsed reply
for f in glob.glob(f"{O}/judge/*.json"):
    j, b = os.path.basename(f)[:-5].split("__", 1)
    try:
        d = json.loads(re.findall(r"\{[^{}]*\}", open(f).read())[-1])
        d["ok"] = all(d.get(g) == "pass" for g in G)
        d["s"] = 100 * sum(w * (d[k] - 1) for k, w in W.items()) / (4 * sum(W.values())) if d["ok"] else 0
        J[(j, b)] = d
    except Exception:
        pass

if arg("--notes"):
    v = arg("--notes")[0]
    for (j, b), d in sorted(J.items(), key=lambda x: (x[0][1], x[0][0])):
        if b.rsplit(".", 2)[0] == v:
            print(f"{b.split('.', 1)[1]} {j.split('_', 1)[-1]} {d['s']:.0f}: {d.get('note', '')}")
    sys.exit()

if arg("--pairs"):
    a, b = arg("--pairs", 2)
    out, key = [], []
    for i, task in enumerate(tasks, 1):
        pair = [a, b]
        random.shuffle(pair)
        key.append(f"task {i}: A={pair[0]} B={pair[1]}")
        out.append(f"## Task {i}\n\n> {task}\n")
        out += [f"### {l}\n\n{read(f'{v}.t{i}.r1', 'txt') or '(no output)'}\n" for l, v in zip("AB", pair)]
    open(f"{D}/pairs.md", "w").write("\n".join(out))
    open(f"{D}/pairs-key.txt", "w").write("\n".join(key) + "\n")
    sys.exit(print(f"wrote {D}/pairs.md (key in pairs-key.txt)"))


def trial(b):  # mean score over judges and gate pass; a missing output is a failed trial
    if b not in gen:
        return 0.0, False
    ds = [J[(j, b)] for j in judges if (j, b) in J]
    return (mean([d["s"] for d in ds]), all(d["ok"] for d in ds)) if ds else (None, None)


def by_task(v):
    out = []
    for t in range(1, len(tasks) + 1):
        ts = [trial(f"{v}.t{t}.r{r}") for r in range(1, reps + 1)]
        ts = [x for x in ts if x[0] is not None]
        out.append((mean([s for s, _ in ts]), bool(ts) and all(ok for _, ok in ts)))
    return out


def paired(v):
    if "control" not in arms:
        return None
    ds = [a[0] - c[0] for a, c in zip(by_task(v), by_task("control")) if a[0] == a[0] and c[0] == c[0]]
    if len(ds) < 2:
        return None
    m = mean(ds)
    h = T95[max(k for k in T95 if k <= len(ds) - 1)] * st.stdev(ds) / len(ds) ** 0.5 if len(ds) <= 31 else 1.96 * st.stdev(ds) / len(ds) ** 0.5
    return m, m - h, m + h


aa = paired("aa") if "aa" in arms else None
floor = abs(aa[0]) if aa else 0
jn = [j.split("_", 1)[-1][:15] for j in judges]
print(f"{SET}: {len(tasks)} tasks x {reps} trials")
print(f"{'arm':12}" + "".join(f"{j:>16}" for j in jn) + f"{'gap':>6}  {'Δ control [95% CI]':>22} {'verdict':>8}{'pass^k':>7}{'words':>6}{'tok':>6}  "
      + " ".join(f"{k[:6]:>6}" for k in W))
for v in arms:
    bs = [c for c in cells if c.startswith(v + ".")]
    per = [mean([J[(j, b)]["s"] for b in bs if (j, b) in J]) for j in judges]
    p = paired(v)
    if v == "control":
        ci, verdict = "", "base"
    elif p is None:
        ci, verdict = "n/a", ""
    else:
        ci = f"{p[0]:+.1f} [{p[1]:+.1f}, {p[2]:+.1f}]"
        verdict = "floor" if v == "aa" else "win" if p[1] > 0 and p[0] > floor else "loss" if p[2] < 0 else "tie"
    pk = f"{sum(ok for _, ok in by_task(v)) / len(tasks):.0%}" if G else "-"
    words = mean([len(read(b, "txt").split()) for b in bs if b in gen])
    tok = mean([int(read(b, "tok") or 0) for b in bs if b in gen])
    crit = [mean([J[(j, b)][k] for j in judges for b in bs if (j, b) in J and k in J[(j, b)]]) for k in W]
    print(f"{v:12}" + "".join(f"{x:16.1f}" for x in per) + f"{max(per) - min(per):6.1f}  {ci:>22} {verdict:>8}{pk:>7}{words:6.0f}{tok:6.0f}  "
          + " ".join(f"{c:6.1f}" for c in crit))

print("\njudge disagreement > 1 point (fix the criterion wording, then rejudge):")
flag = False
for v in arms:
    bs = [c for c in cells if c.startswith(v + ".")]
    for k in W:
        ms = [mean([J[(j, b)][k] for b in bs if (j, b) in J and k in J[(j, b)]]) for j in judges]
        if len(ms) > 1 and max(ms) - min(ms) > 1:
            flag = True
            print(f"  {v} {k}: " + " ".join(f"{n}={m:.1f}" for n, m in zip(jn, ms)))
    fails = [sum(1 for b in bs if (j, b) in J and not J[(j, b)]["ok"]) for j in judges]
    if G and len(set(fails)) > 1:
        flag = True
        print(f"  {v} gate fails: " + " ".join(f"{n}={x}" for n, x in zip(jn, fails)))
if not flag:
    print("  none")

placebo = {v for v in arms if not re.sub(r"(?s)\A---\n.*?\n---\n", "", open(f"{D}/variants/{v}.md").read()).strip()}
pts = [(len(read(b, "txt").split()), d["s"]) for (j, b), d in J.items() if d["ok"] and b.rsplit(".", 2)[0] not in placebo]
if len(pts) > 2 and len({w for w, _ in pts}) > 1:
    xs, ys = zip(*pts)  # Pearson by hand: statistics.correlation is 3.10+, dev-flow's floor is 3.9
    mx, my = mean(xs), mean(ys)
    cov = sum((x - mx) * (y - my) for x, y in pts)
    sd = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
    print(f"\nlength bias: corr(words, score) = {cov / sd if sd else 0:.2f}")
miss_gen = [c for c in cells if c not in gen]
miss_j = [f"{j}__{b}" for b in cells if b in gen for j in judges if (j, b) not in J]
if miss_gen:
    print(f"\nfailed trials, scored 0 (rerun run.sh to retry): {' '.join(miss_gen)}")
if miss_j:
    print(f"\nmissing judgments, skipped (rerun run.sh to retry): {' '.join(miss_j)}")
