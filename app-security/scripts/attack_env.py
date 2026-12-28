#!/usr/bin/env python3
"""attack_env.py — a copy of the app to attack, and to throw away. It deletes only what it wrote down as its own.

    attack_env.py new   --root . --ref origin/develop      a clean copy of that commit, in a folder of its own; prints its id
    attack_env.py check ID                                 is its .env free of the project's real secrets? (exit 1: no)
    attack_env.py run   ID -- pnpm install                 a command in the copy, with the copy's variables only
    attack_env.py start ID --port 3100 -- pnpm start       the app, in the background; waits until it answers
    attack_env.py note  ID --what "preview database" --ref br-123 --delete "<command>"     something created elsewhere
    attack_env.py gone  ID --ref br-123                    that one was deleted, and somebody looked
    attack_env.py down  ID                                 stop, delete, and say what is left (exit 1: something is)
    attack_env.py list                                     the copies still on this machine

Containers, volumes and networks are the run's own when created with `--label dev-flow-attack=ID`; `down` removes those and no
others. The copy is a local clone with no remote: files git ignores, such as .env, are not in it. Stdlib only, Linux and macOS.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "dev-flow" / "attack"
LABEL = "dev-flow-attack"
LIVE = re.compile(r"\b(sk|rk|pk)_live_|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY")


class Refused(Exception):
    pass


def place(run: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]{8}", run) or not (HOME / run / "run.json").is_file() or (HOME / run).is_symlink():
        raise Refused(f"no copy called {run!r}: `list` shows them")
    return HOME / run


def load(run: str) -> dict:
    return json.loads((place(run) / "run.json").read_text(encoding="utf-8"))


def save(run: str, record: dict) -> None:
    (HOME / run / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


def sh(*args: str, cwd: Path | None = None) -> str:
    got = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if got.returncode:
        raise Refused(f"{' '.join(args[:3])}: {got.stderr.strip()[:300]}")
    return got.stdout.strip()


def new(root: Path, ref: str) -> str:
    top = Path(sh("git", "-C", str(root), "rev-parse", "--show-toplevel"))
    sha = sh("git", "-C", str(top), "rev-parse", "--verify", f"{ref}^{{commit}}")
    run = secrets.token_hex(4)
    folder = HOME / run
    folder.mkdir(parents=True, mode=0o700)
    (folder / "home").mkdir()
    save(run, {"id": run, "root": str(top), "ref": ref, "sha": sha, "elsewhere": []})
    sh("git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(top), str(folder / "app"))
    sh("git", "-C", str(folder / "app"), "checkout", "-q", "--detach", sha)
    sh("git", "-C", str(folder / "app"), "remote", "remove", "origin")   # nothing here can be pushed
    return run


def variables(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        got = re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$", line)
        if got:
            out[got.group(1)] = re.sub(r"^(['\"])(.*)\1$", r"\2", got.group(2))
    return out


def envs(folder: Path) -> list[Path]:
    return [x for x in folder.rglob(".env*") if x.is_file() and "node_modules" not in x.parts
            and not re.search(r"example|sample|template", x.name)]


def unsafe(run: str) -> list[str]:
    """Names, never values. A value of the project's own .env files that is long enough to be a secret must not be here."""
    record, folder = load(run), place(run)
    real = {}
    for f in envs(Path(record["root"])):
        for name, value in variables(f).items():
            if len(value) >= 12 and not re.search(r"localhost|127\.0\.0\.1|^file:", value):
                real.setdefault(value, f"{name} in {f.name}")
    bad = []
    for f in envs(folder / "app"):
        for name, value in variables(f).items():
            if value in real:
                bad.append(f"{name} ({f.name}) is the same as the project's own {real[value]}")
            elif LIVE.search(value):
                bad.append(f"{name} ({f.name}) looks like a live key")
    return bad


def clean(run: str) -> dict:
    """The agent's own shell may hold real keys: the copy gets the path, a home of its own, and its .env files."""
    bad = unsafe(run)
    if bad:
        raise Refused("; ".join(bad) + ". Use a test key or an invented value")
    got = {k: os.environ[k] for k in ("PATH", "LANG", "TERM", "SHELL", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE",
                                      "NODE_EXTRA_CA_CERTS") if k in os.environ}
    return {**got, "HOME": str(HOME / run / "home"), "CI": "1"}


def born(pid: int) -> str:
    return subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def start(run: str, port: int, command: list[str], wait: int) -> str:
    record, env = load(run), clean(run)
    if record.get("process"):
        raise Refused("this copy is already running")
    url = f"http://localhost:{port}"
    if answers(url):
        raise Refused(f"something else already answers on {url}: choose another port, or Strix would attack that")
    with (HOME / run / "app.log").open("ab") as log:
        p = subprocess.Popen(command, cwd=HOME / run / "app", env={**env, "PORT": str(port)}, stdout=log, stderr=log,
                             stdin=subprocess.DEVNULL, start_new_session=True)
    record["process"] = {"pid": p.pid, "born": born(p.pid)}
    record["url"] = url
    save(run, record)
    for _ in range(wait):
        if answers(url):
            return url
        if p.poll() is not None:
            break
        time.sleep(1)
    raise Refused(f"the app does not answer on {url}: read {HOME / run / 'app.log'}, then `down {run}`")


def answers(url: str) -> bool:
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5)
        return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


def group(pid: int) -> list[str]:
    rows = subprocess.run(["ps", "-A", "-o", "pgid=,stat="], capture_output=True, text=True).stdout.split("\n")
    return [r for r in rows if r.split() and r.split()[0] == str(pid) and not r.split()[1].startswith("Z")]


def stop(process: dict) -> str | None:
    pid = process["pid"]
    now = born(pid)
    if now and now != process["born"]:   # the number was given to somebody else's program
        return None
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if not group(pid):
            return None
        try:
            os.killpg(pid, sig)
        except ProcessLookupError:
            return None
        for _ in range(20):
            if not group(pid):
                return None
            time.sleep(0.25)
    return f"process group {pid} does not stop"


def docker(run: str) -> list[str]:
    if not shutil.which("docker"):
        return []
    left, mark = [], f"label={LABEL}={run}"
    for kind, ls, rm in (("container", ["ps", "-aq"], ["rm", "-f", "-v"]), ("volume", ["volume", "ls", "-q"], ["volume", "rm"]),
                         ("network", ["network", "ls", "-q"], ["network", "rm"])):
        got = subprocess.run(["docker", *ls, "--filter", mark], capture_output=True, text=True)
        if got.returncode:   # nobody can tell: say so only if this run ever used Docker
            return ["Docker does not answer: containers of this copy were not looked for"] if load(run).get("docker") else []
        for x in got.stdout.split():
            if subprocess.run(["docker", *rm, x], capture_output=True).returncode:
                left.append(f"{kind} {x}")
    return left


def down(run: str) -> list[str]:
    record, folder, left = load(run), place(run), []
    if record.get("process"):
        still = stop(record["process"])
        left += [still] if still else []
    left += docker(run)
    left += [f"{x['what']} {x['ref']}: {x['delete']}, then `gone {run} --ref {x['ref']}`" for x in record["elsewhere"]]
    if not left:
        shutil.rmtree(folder)
    return left


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--root", type=Path, default=Path("."))
    n.add_argument("--ref", required=True, help="the commit to attack")
    for name in ("check", "run", "start", "note", "gone", "down"):
        sub.add_parser(name).add_argument("id")
    sub.choices["start"].add_argument("--port", type=int, required=True)
    sub.choices["start"].add_argument("--wait", type=int, default=90, help="seconds")
    for name in ("note", "gone"):
        sub.choices[name].add_argument("--ref", required=True)
    sub.choices["note"].add_argument("--what", required=True)
    sub.choices["note"].add_argument("--delete", required=True, help="the command that deletes exactly this one")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("run", "start") and not command:
            raise Refused("the command goes after --")
        if a.cmd == "new":
            run = new(a.root, a.ref)
            print(f"id: {run}\ncopy: {HOME / run / 'app'}\nlabel for containers: --label {LABEL}={run}")
        elif a.cmd == "check":
            bad = unsafe(a.id)
            print("\n".join(bad) or "no secret of the project in the copy")
            return 1 if bad else 0
        elif a.cmd == "run":
            record = load(a.id)
            if "docker" in " ".join(command):
                record["docker"] = True
                save(a.id, record)
            return subprocess.run(command, cwd=HOME / a.id / "app", env=clean(a.id)).returncode
        elif a.cmd == "start":
            print(f"running: {start(a.id, a.port, command, a.wait)}")
        elif a.cmd in ("note", "gone"):
            record = load(a.id)
            keep = [x for x in record["elsewhere"] if x["ref"] != a.ref]
            if a.cmd == "gone" and len(keep) == len(record["elsewhere"]):
                raise Refused(f"{a.ref} is not on the list of this copy")
            record["elsewhere"] = keep + ([{"what": a.what, "ref": a.ref, "delete": a.delete}] if a.cmd == "note" else [])
            save(a.id, record)
            print(f"{len(record['elsewhere'])} thing(s) to delete elsewhere")
        elif a.cmd == "down":
            left = down(a.id)
            print("\n".join(["still there:", *left]) if left else "stopped and deleted, nothing left")
            return 1 if left else 0
        else:
            for f in sorted(HOME.glob("*/run.json")):
                r = json.loads(f.read_text(encoding="utf-8"))
                print(f"{r['id']}  {r['sha'][:8]}  {r['root']}  {r.get('url', 'not running')}")
    except (Refused, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
