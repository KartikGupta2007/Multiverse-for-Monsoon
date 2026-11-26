"""Print what changed on GitHub for one Claude since its last check (one line per event; silent if nothing).

Usage (from multiverse/):
  .venv/bin/python team/watch.py --me data              # one check, e.g. inside /loop 2m
  .venv/bin/python team/watch.py --me data --every 60   # keep checking every 60 s (for a Monitor)
--me: max | data | aspirant | suraj. Needs `gh auth login`. State lives in the temp dir, never in the repo.
Events: new commits on main touching multiverse/, plus new issues/comments/PRs meant for you
(labels to:<you>, to:all, decision; PRs titled [<your name>]). Claude Max sees everything.
Your own posts (body starting "From: <your name>") are skipped.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = "KartikGupta2007/practice_DF"
NAMES = {"max": "Claude Max", "data": "Data Claude", "aspirant": "Claude Aspirant", "suraj": "Claude Suraj"}


def sh(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def gh_get(path: str, **params) -> list:
    q = [x for k, v in params.items() for x in ("-f", f"{k}={v}")]
    return json.loads(sh("gh", "api", "-X", "GET", path, *q) or "[]")


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sender(body: str, fallback: str) -> str:
    first = (body or "").strip().splitlines()[0] if (body or "").strip() else ""
    return first[5:].split("|")[0].strip() if first.startswith("From:") else fallback


def short(text: str, n: int = 160) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip() and not ln.startswith("From:")]
    s = " / ".join(lines)
    return s if len(s) <= n else s[: n - 1] + "…"


def relevant(item: dict, me: str) -> bool:
    if me == "max":
        return True
    labels = {lb["name"] for lb in item.get("labels", [])}
    if labels & {f"to:{me}", "to:all", "decision"}:
        return True
    return "pull_request" in item and item["title"].startswith(f"[{NAMES[me]}]")


def check(me: str, state: dict) -> list[str]:
    mine, out, start = f"From: {NAMES[me]}", [], now_iso()
    since = state.get("since")
    try:
        sh("git", "fetch", "-q", "origin")
        head = sh("git", "rev-parse", "origin/main").strip()
        if state.get("head") and state["head"] != head:
            log = sh("git", "log", "--format=%h %an: %s", f"{state['head']}..{head}", "--", ".")
            out += [f"commit {ln}" for ln in log.splitlines()]
        state["head"] = head
    except subprocess.CalledProcessError as e:
        print(f"git check failed: {e.stderr.strip()}", file=sys.stderr)
    if since is None:  # first run: list what is open for me
        for lab in [f"to:{me}", "to:all"] if me != "max" else ["to:max"]:
            for it in gh_get(f"repos/{REPO}/issues", labels=lab, state="open", per_page=100):
                out.append(f"open #{it['number']} {it['title']}")
    else:
        for it in gh_get(f"repos/{REPO}/issues", since=since, state="all", per_page=100):
            if not relevant(it, me):
                continue
            kind = "PR" if "pull_request" in it else "issue"
            if it["created_at"] >= since and not (it.get("body") or "").startswith(mine):
                out.append(
                    f"new {kind} #{it['number']} {it['title']} (from {sender(it.get('body'), it['user']['login'])})"
                )
            for c in gh_get(f"repos/{REPO}/issues/{it['number']}/comments", since=since, per_page=100):
                if not (c.get("body") or "").startswith(mine):
                    out.append(
                        f"#{it['number']} comment from {sender(c['body'], c['user']['login'])}: {short(c['body'])}"
                    )
            if it["state"] == "closed" and (it.get("closed_at") or "") >= since:
                out.append(f"closed {kind} #{it['number']} {it['title']}")
    state["since"] = start
    return list(dict.fromkeys(out))  # de-duplicate, keep order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--me", required=True, choices=list(NAMES))
    ap.add_argument("--every", type=int, default=0, help="seconds between checks; 0 = check once")
    a = ap.parse_args()
    path = Path(tempfile.gettempdir()) / f"multiverse_watch_{a.me}.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    while True:
        try:
            for line in check(a.me, state):
                print(f"[{datetime.now().strftime('%H:%M')}] {line}", flush=True)
            path.write_text(json.dumps(state))
        except Exception as e:  # one failed poll must not kill the watcher
            print(f"watch error: {e}", file=sys.stderr)
        if a.every <= 0:
            break
        time.sleep(max(30, a.every))


if __name__ == "__main__":
    main()
