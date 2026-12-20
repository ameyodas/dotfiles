#!/usr/bin/env python3
"""After a git push: one quiet notification when the commit's GitHub checks finish.

fish runs this after every successful `git push` (or `gp`) in a terminal
(.config/fish/conf.d/ci-notify.fish). It returns at once and waits in the background:
  - not a GitHub repo, `gh` not signed in, or no workflow run shows up within 3 minutes: nothing
  - otherwise, when every run for the pushed commit has finished: "CI passed" or "CI failed: <workflow>",
    with Open (the failed run, or the first one) and how long it took
It gives up quietly after 90 minutes. One watcher per commit, so pushing twice doesn't double up.

  desk ci-watch [DIR]     watch the commit at HEAD in DIR (default: here)
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from desklib import RUNTIME  # noqa: E402

APPEAR = 3 * 60          # how long to wait for runs to show up (s)
GIVE_UP = 90 * 60        # stop watching after this long (s)
POLL = 20                # how often to ask GitHub (s)
OK = {"success", "skipped", "neutral"}


def out(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def runs(sha, cwd):
    raw = out(["gh", "run", "list", "--commit", sha, "--limit", "30",
               "--json", "databaseId,workflowName,status,conclusion,url,event"], cwd)
    try:
        return [r for r in json.loads(raw or "[]") if r.get("event") != "dynamic"]
    except ValueError:
        return []


def took(secs):
    m, s = divmod(int(secs), 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


def watch(cwd):
    sha = out(["git", "rev-parse", "HEAD"], cwd)
    repo = out(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], cwd)
    if not sha or not repo:
        return
    lock = os.path.join(RUNTIME, "ci-watch", sha)
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))   # another watcher has this commit already
    except FileExistsError:
        return
    try:
        branch = out(["git", "branch", "--show-current"], cwd) or sha[:7]
        branch = branch if len(branch) <= 32 else branch[:31] + "…"
        start = time.time()
        while True:
            time.sleep(POLL if time.time() - start > 30 else 8)
            rs = runs(sha, cwd)
            if not rs:
                if time.time() - start > APPEAR:
                    return                                   # no CI for this repo / branch
                continue
            if all(r["status"] == "completed" for r in rs):
                break
            if time.time() - start > GIVE_UP:
                return
        name = repo.split("/")[-1]
        bad = [r for r in rs if r["conclusion"] not in OK]
        where = f"{name} · {branch} · {took(time.time() - start)}"
        if not bad:
            n = len(rs)
            title, icon, url = "CI passed", "emblem-ok-symbolic", rs[0]["url"]
            body = f"{where}\n{n} workflow{'s' if n != 1 else ''}"
        elif all(r["conclusion"] == "cancelled" for r in bad):
            title, icon, url = "CI cancelled", "dialog-warning", bad[0]["url"]
            body = where
        else:
            failed = [r for r in bad if r["conclusion"] != "cancelled"]
            title, icon, url = f"CI failed: {failed[0]['workflowName']}", "dialog-error", failed[0]["url"]
            body = where + (f"\nand {len(failed) - 1} more" if len(failed) > 1 else "")
        chosen = subprocess.run(["notify-send", "-a", "GitHub", "-i", icon, "-A", "open=Open", "--wait",
                                 title, body], capture_output=True, text=True).stdout.strip()
        if chosen == "open":
            subprocess.Popen(["xdg-open", url], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        os.remove(lock)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--bg"]
    cwd = os.path.abspath(args[0]) if args else os.getcwd()
    if "--bg" in sys.argv:
        watch(cwd)
    else:                                                    # return to the shell at once
        subprocess.Popen([sys.executable, os.path.realpath(__file__), cwd, "--bg"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
