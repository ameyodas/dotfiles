#!/usr/bin/env python3
"""Notification digest: while Do Not Disturb is on, keep a tally of what came in (app and
title, in memory only); when it goes off, send one summary like "While you were away: 6 Slack,
2 Mail" with an Open button for the notification centre. Nothing if nothing came in or DND was
on for under a minute. The notifications themselves stay in swaync's centre as before.

Event-driven: `swaync-client --subscribe` for the DND state, `dbus-monitor` for Notify calls.
Toggle: Spotlight > "Notification digest"."""
import sys
import os
import json
import re
import subprocess
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from desklib import setting  # noqa: E402   ~/.config/desk/config.toml

MIN_DND = setting("notify_digest", "min_dnd", 60)   # seconds of DND before a digest is worth sending


class Digest:
    def __init__(self):
        self.dnd, self.since, self.seen = None, 0.0, []     # seen: [(app, title)]

    def on_state(self, line):
        try:
            dnd = bool(json.loads(line).get("dnd"))
        except ValueError:
            return
        if dnd == self.dnd:
            return
        if dnd:
            self.since, self.seen = time.time(), []
        elif self.dnd and self.seen and time.time() - self.since >= MIN_DND:
            threading.Thread(target=send, args=(self.seen,), daemon=True).start()
        self.dnd = dnd

    def on_notify(self, app, replaces, title):
        if self.dnd and replaces == 0:                  # an update to one already counted isn't new
            self.seen.append((app or "Unknown", title))


def send(seen):
    by = {}
    for app, title in seen:
        by.setdefault(app, []).append(title)
    apps = sorted(by.items(), key=lambda kv: -len(kv[1]))
    head = "While you were away: " + ", ".join(f"{len(t)} {a}" for a, t in apps[:4]) + \
        (f" and {len(apps) - 4} more" if len(apps) > 4 else "")
    body = "\n".join(f"<b>{esc(a)}</b>  {esc(t[-1])}" for a, t in apps[:5] if t[-1])
    try:
        out = subprocess.run(["notify-send", "-a", "Do Not Disturb", "-i", "notifications",
                              "-A", "open=Open", head, body], capture_output=True, text=True).stdout
    except OSError:
        return
    if out.strip() == "open":
        subprocess.run(["swaync-client", "-op"], capture_output=True)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main():
    d, lock = Digest(), threading.Lock()
    state = subprocess.Popen(["swaync-client", "--subscribe"], stdout=subprocess.PIPE, text=True)
    mon = subprocess.Popen(["dbus-monitor", "--session",
                            "interface='org.freedesktop.Notifications',member='Notify'"],
                           stdout=subprocess.PIPE, text=True)

    def states():
        for line in state.stdout:
            with lock:
                d.on_state(line)
        mon.kill()                                     # a source died: exit so systemd restarts us

    threading.Thread(target=states, daemon=True).start()
    args = None                                        # the Notify call being read: its arguments so far
    for line in mon.stdout:
        if "member=Notify" in line:
            args = []
        elif args is not None:
            m = re.match(r'\s+(string|uint32) "?(.*?)"?$', line)
            if not m:
                continue                               # a body's later lines
            args.append(m.group(2))
            if len(args) == 4:                         # app, replaces id, icon, summary
                with lock:
                    d.on_notify(args[0], int(args[1]) if args[1].isdigit() else 0, args[3])
                args = None
    state.kill()


if __name__ == "__main__":
    main()
