#!/usr/bin/env python3
"""Terminal here (Super+Enter): kitty opens in the folder you're working in, instead of always ~.

  a terminal (kitty, WezTerm, Ghostty…)  the folder of what's in front in it: the shell, or nvim, yazi,
                                         lazygit… running there; inside tmux, the active pane's folder
  Windsurf / VS Code / Cursor            the project open in that window (its title names the folder;
                                         the editor's own list of opened folders gives the full path)
  anything else, or no folder found      your home folder, as before

  desk terminal-here [--print]           --print: only say which folder it would use
"""
import json
import os
import re
import subprocess
import sys
from urllib.parse import unquote, urlparse

HOME = os.path.expanduser("~")
TERMINALS = re.compile(r"kitty|wezterm|ghostty|alacritty|foot|konsole|herdr", re.I)
EDITORS = {"windsurf": "Windsurf", "code": "Code", "code-oss": "Code - OSS", "vscodium": "VSCodium", "cursor": "Cursor"}


def active_window():
    try:
        return json.loads(subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True, text=True,
                                         timeout=2).stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def stat_fields(pid):
    """/proc/PID/stat after the command name: [state, ppid, pgrp, session, tty_nr, tpgid, ...]"""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()
    except OSError:
        return None


def descendants(root):
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            f = stat_fields(d)
            if f:
                kids.setdefault(int(f[1]), []).append(int(d))
    out, todo = [], [root]
    while todo:
        p = todo.pop()
        for c in kids.get(p, []):
            out.append(c)
            todo.append(c)
    return out


def tty_of(pid):
    try:
        t = os.readlink(f"/proc/{pid}/fd/0")
    except OSError:
        return None
    return t if t.startswith("/dev/pts/") else None


def cwd_of(pid):
    try:
        d = os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None
    return d if os.path.isdir(d) else None


def terminal_folder(pid):
    """The folder of the foreground program on the terminal's most recently typed-into tty."""
    ttys = {}                                         # tty -> a process on it (to read the foreground group)
    for p in descendants(pid):
        t = tty_of(p)
        if t and t not in ttys:
            ttys[t] = p
    if not ttys:
        return None

    def typed(t):                                     # a tty's atime moves when you type into it
        try:
            return os.stat(t).st_atime
        except OSError:
            return 0
    tty = max(ttys, key=typed)
    f = stat_fields(ttys[tty])
    front = int(f[5]) if f and int(f[5]) > 0 else ttys[tty]
    comm = ""
    try:
        with open(f"/proc/{front}/comm") as fh:
            comm = fh.read().strip()
    except OSError:
        pass
    if comm.startswith("tmux"):                       # the tmux client: ask its server for the active pane
        try:
            with open(f"/proc/{front}/cmdline", "rb") as fh:
                args = fh.read().decode(errors="replace").split("\0")
            sock = []                                 # the client's own server (-L name / -S path), if not the default
            for flag in ("-L", "-S"):
                if flag in args[:-1]:
                    sock = [flag, args[args.index(flag) + 1]]
            d = subprocess.run(["tmux", *sock, "display-message", "-p", "-c", tty, "#{pane_current_path}"],
                               capture_output=True, text=True, timeout=2).stdout.strip()
            if os.path.isdir(d):
                return d
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return cwd_of(front) or cwd_of(ttys[tty])


def editor_folder(cls, title):
    """The window title names the project folder ("file.py - dotfiles - Windsurf"); the editor's list of
    opened folders (workspaceStorage/*/workspace.json) has its full path."""
    store = os.path.join(HOME, ".config", EDITORS[cls], "User", "workspaceStorage")
    parts = [p.strip(" ●") for p in re.split(r" [-—] ", title)][:-1]   # the last part is the app's name
    if not parts or not os.path.isdir(store):
        return None
    folders = []
    for d in os.listdir(store):
        f = os.path.join(store, d, "workspace.json")
        try:
            with open(f) as fh:
                uri = json.load(fh).get("folder", "")
            folders.append((os.path.getmtime(f), unquote(urlparse(uri).path)))
        except (OSError, ValueError):
            continue
    folders.sort(reverse=True)                        # most recently used first, if two share a name
    for name in reversed(parts):                      # the folder is usually the part just before the app
        for _, path in folders:
            if os.path.basename(path.rstrip("/")) == name and os.path.isdir(path):
                return path
    return None


def folder_for(w):
    cls, title, pid = (w.get("class") or ""), (w.get("title") or ""), w.get("pid") or 0
    if TERMINALS.search(cls) and pid > 0:
        return terminal_folder(pid)
    if cls.lower() in EDITORS:
        return editor_folder(cls.lower(), title)
    return None


def main():
    folder = folder_for(active_window()) or HOME
    if "--print" in sys.argv:
        print(folder)
        return 0
    subprocess.Popen(["kitty", "--directory", folder], cwd=folder, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
