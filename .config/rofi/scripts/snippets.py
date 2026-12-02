#!/usr/bin/env python3
"""Text snippets (Super+;): pick one in rofi and it's typed into the app you were in (wtype).
Shift+Enter copies it to the clipboard instead. The last row opens the snippets file.

Snippets live in ~/.config/hypr/snippets.toml (key, optional desc, text with {placeholders}).
  snippets.py              the picker
  snippets.py KEY          type that snippet straight away (for binding one to its own key)
"""
import datetime
import html
import json
import os
import re
import subprocess
import sys
import time
import tomllib
import uuid

FILE = os.path.expanduser("~/.config/hypr/snippets.toml")
THEME = os.path.expanduser("~/.config/rofi/theme.rasi")


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def load():
    try:
        with open(FILE, "rb") as f:
            return [s for s in tomllib.load(f).get("snippet", []) if s.get("key") and "text" in s]
    except (OSError, tomllib.TOMLDecodeError) as e:
        notify(f"snippets.toml: {e}")
        return []


def notify(msg):
    subprocess.Popen(["notify-send", "-a", "Snippets", "Snippets", msg])


def focused_cwd():
    """The working folder of the focused window's deepest child process (a terminal's shell)."""
    try:
        pid = json.loads(sh("hyprctl", "activewindow", "-j") or "{}").get("pid")
    except ValueError:
        return ""
    if not pid:
        return ""
    pid = str(pid)
    for _ in range(8):                       # terminal -> shell -> ... (follow the newest child)
        kids = []
        for task in os.listdir(f"/proc/{pid}/task") if os.path.isdir(f"/proc/{pid}/task") else []:
            try:
                kids += open(f"/proc/{pid}/task/{task}/children").read().split()
            except OSError:
                pass
        if not kids:
            break
        pid = max(kids, key=int)
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return ""


def fill(text):
    now = datetime.datetime.now().astimezone()
    cache = {}

    def value(name):
        if name in cache:
            return cache[name]
        v = {
            "date": lambda: now.strftime("%Y-%m-%d"),
            "time": lambda: now.strftime("%H:%M"),
            "now": lambda: now.strftime("%a %-d %b %Y, %H:%M"),
            "iso": lambda: now.isoformat(timespec="seconds"),
            "weekday": lambda: now.strftime("%A"),
            "clip": lambda: sh("wl-paste", "-n"),
            "uuid": lambda: str(uuid.uuid4()),
            "cwd": focused_cwd,
            "branch": lambda: sh("git", "-C", focused_cwd() or ".", "branch", "--show-current").strip(),
        }.get(name)
        cache[name] = v() if v else "{" + name + "}"
        return cache[name]

    text = text.replace("{{", "\0").replace("}}", "\1")
    text = re.sub(r"\{(\w+)\}", lambda m: value(m.group(1)), text)
    return text.replace("\0", "{").replace("\1", "}")


def type_text(text):
    time.sleep(0.15)                          # let rofi close and focus return to the app
    subprocess.run(["wtype", "--", text])


def preview(text):
    one = text.strip().replace("\n", " ⏎ ")
    return one if len(one) <= 60 else one[:59] + "…"


def main():
    snippets = load()
    if len(sys.argv) > 1:
        s = next((s for s in snippets if s["key"] == sys.argv[1]), None)
        if s:
            type_text(fill(s["text"]))
        return
    rows = []
    for s in snippets:
        hint = s.get("desc") or preview(s["text"])
        rows.append(f'<span font_family="JetBrainsMono Nerd Font Propo" size="small">{html.escape(s["key"])}</span>'
                    f'   <span alpha="55%">{html.escape(hint)}</span>')
    rows.append('<span alpha="45%">Edit snippets…</span>')
    r = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-no-custom", "-format", "i", "-p", "", "-matching", "fuzzy",
         "-kb-accept-alt", "", "-kb-custom-1", "Shift+Return",
         "-mesg", "Enter types it  ·  Shift+Enter copies it",
         "-theme", THEME, "-theme-str", """
            window   { width: 560px; }
            entry    { placeholder: "Snippets..."; }
            listview { lines: 10; spacing: 2px; }
            element  { padding: 7px 12px; }
            element-icon { enabled: false; }
            element-text { font: "SF Pro Text 10.5"; }
         """],
        input="\n".join(rows), capture_output=True, text=True)
    pick = r.stdout.strip()
    if not pick.isdigit():
        return
    i = int(pick)
    if i == len(snippets):
        subprocess.Popen(["xdg-open", FILE], start_new_session=True)
        return
    text = fill(snippets[i]["text"])
    if r.returncode == 10:                    # Shift+Enter: copy
        subprocess.run(["wl-copy", "--", text])
        notify(f"Copied “{snippets[i]['key']}”")
    else:
        type_text(text)


if __name__ == "__main__":
    main()
