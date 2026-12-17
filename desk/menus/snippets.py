#!/usr/bin/env python3
"""Text snippets (Super+;): pick one in rofi and it's pasted into the app you were in (desk/actions/paste.sh).
  Enter          type it
  Shift+Enter    copy it to the clipboard instead
  Ctrl+E         edit the snippets (snippets.toml)
  Ctrl+Shift+E   edit the private snippets (snippets.local.toml; made from a template if missing)

Each row: a small icon, the key (a lock if it's private), then what it will type, already filled in.
Recently used snippets come first; the rest follow in file order, private ones first.

Snippets live in ~/.config/hypr/snippets.toml (key, optional desc, optional icon, text with
{placeholders}), and personal ones (email, phone...) in snippets.local.toml beside it, which git
ignores so they never reach the public repo. A private key hides a shared one of the same name.
  desk snippets              the picker
  desk snippets KEY          type that snippet straight away (for binding one to its own key)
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
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

FILE = os.path.expanduser("~/.config/hypr/snippets.toml")
LOCAL = os.path.expanduser("~/.config/hypr/snippets.local.toml")   # private, gitignored
LOCAL_TEMPLATE = """# Private snippets: same format as snippets.toml, but git ignores this file, so personal
# details (email, phone, address...) stay on this machine. Shown with a lock in the Super+; picker.

[[snippet]]
key = "email"
text = "you@example.com"
"""
THEME = os.path.expanduser("~/.config/rofi/theme.rasi")
RECENT = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                      "snippets", "recent.json")

MONO = "JetBrainsMono Nerd Font Mono"   # the key column: one cell per letter, so the columns line up
ICONS = "tabler-icons"
LOCK = ""
# icon for a snippet without its own `icon`: by the placeholder it uses, else by what it types
ICON_BY_PLACEHOLDER = [
    (("date", "now", "iso", "weekday"), ""),   # calendar
    (("time",), ""),                           # clock
    (("uuid",), "𐂖"),                           # tag
    (("branch",), ""),                         # git branch
    (("cwd",), ""),                            # folder
    (("clip",), ""),                           # clipboard
]
ICON_EMAIL, ICON_PHONE, ICON_TEXT = "", "", ""


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def notify(msg):
    subprocess.Popen(["notify-send", "-a", "Snippets", "-i", "accessories-text-editor", msg])


def load_file(path, required, private):
    try:
        with open(path, "rb") as f:
            found = [s for s in tomllib.load(f).get("snippet", []) if s.get("key") and "text" in s]
    except FileNotFoundError:
        if required:
            notify(f"{os.path.basename(path)} is missing")
        return []
    except (OSError, tomllib.TOMLDecodeError) as e:
        notify(f"{os.path.basename(path)}: {e}")
        return []
    for s in found:
        s["private"] = private
    return found


def load():
    """Private snippets first; a private key hides a shared one of the same name."""
    private = load_file(LOCAL, False, True)
    keys = {s["key"] for s in private}
    return private + [s for s in load_file(FILE, True, False) if s["key"] not in keys]


def recent():
    try:
        with open(RECENT) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def used(key):
    """Remember when this snippet was last used (for the order next time)."""
    data = recent()
    data[key] = time.time()
    try:
        os.makedirs(os.path.dirname(RECENT), exist_ok=True)
        with open(RECENT + ".tmp", "w") as f:
            json.dump(data, f)
        os.replace(RECENT + ".tmp", RECENT)
    except OSError:
        pass


def by_recent(snippets):
    """Most recently used first; never-used ones after, in file order."""
    last = recent()
    order = {id(s): i for i, s in enumerate(snippets)}
    return sorted(snippets, key=lambda s: (-last.get(s["key"], 0), order[id(s)]))


def edit(path):
    if path == LOCAL and not os.path.exists(LOCAL):
        with open(LOCAL, "w") as f:
            f.write(LOCAL_TEMPLATE)
    subprocess.Popen(["xdg-open", path], start_new_session=True)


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


class Filler:
    """Fills {placeholders}; each value is worked out once, so a row shows exactly what's typed."""

    def __init__(self):
        now = datetime.datetime.now().astimezone()
        self.cache = {}
        self.make = {
            "date": lambda: now.strftime("%Y-%m-%d"),
            "time": lambda: now.strftime("%H:%M"),
            "now": lambda: now.strftime("%a %-d %b %Y, %H:%M"),
            "iso": lambda: now.isoformat(timespec="seconds"),
            "weekday": lambda: now.strftime("%A"),
            "clip": lambda: sh("wl-paste", "-n"),
            "uuid": lambda: str(uuid.uuid4()),
            "cwd": lambda: self.value("_cwd"),
            "branch": lambda: sh("git", "-C", self.value("_cwd") or ".", "branch", "--show-current").strip(),
            "_cwd": focused_cwd,
        }

    def value(self, name):
        if name not in self.cache:
            f = self.make.get(name)
            self.cache[name] = f() if f else "{" + name + "}"
        return self.cache[name]

    def __call__(self, text):
        text = text.replace("{{", "\0").replace("}}", "\1")
        text = re.sub(r"\{(\w+)\}", lambda m: self.value(m.group(1)), text)
        return text.replace("\0", "{").replace("\1", "}")


def placeholders(text):
    return set(re.findall(r"(?<!\{)\{(\w+)\}", text))


def icon(s, filled):
    if s.get("icon"):
        return s["icon"]
    names = placeholders(s["text"])
    for keys, glyph in ICON_BY_PLACEHOLDER:
        if names & set(keys):
            return glyph
    one = filled.strip()
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", one):
        return ICON_EMAIL
    if re.fullmatch(r"\+?[\d\s().-]{7,}", one) and sum(c.isdigit() for c in one) >= 7:
        return ICON_PHONE
    return ICON_TEXT


def type_text(text):
    """Pasted, not typed (desk/actions/paste.sh): typed keys reach Windsurf / VS Code as the wrong
    keys and Chromium apps drop typed emoji. The clipboard gets back what it had."""
    subprocess.run([DESK, "paste", "text"], input=text.encode())


def preview(text):
    one = text.strip().replace("\n", " ⏎ ")
    return one if len(one) <= 60 else one[:59] + "…"


def row(s, filled, width):
    """icon · key (padded) · lock or blank · what it types (or its desc if that's empty / several lines)."""
    hint = preview(filled)
    if s.get("desc") and (not filled.strip() or "\n" in filled.strip()):
        hint = s["desc"]
    lock = LOCK if s["private"] else " "
    return (f'<span font_family="{ICONS}" size="13.2pt" rise="-1464" alpha="55%">{html.escape(icon(s, filled))}</span>   '
            f'<span font_family="{MONO}" size="small">{html.escape(s["key"].ljust(width))}</span>'
            f'<span font_family="{ICONS}" size="11pt" rise="-1220" alpha="45%"> {lock}</span>   '
            f'<span alpha="55%">{html.escape(hint)}</span>')


def main():
    if subprocess.run(["pidof", "-q", "rofi"]).returncode == 0:   # Super+; again: close the open menu
        subprocess.run(["pkill", "-x", "rofi"])
        return
    snippets = load()
    fill = Filler()
    if len(sys.argv) > 1:
        s = next((s for s in snippets if s["key"] == sys.argv[1]), None)
        if s:
            used(s["key"])
            type_text(fill(s["text"]))
        return
    snippets = by_recent(snippets)
    filled = [fill(s["text"]) for s in snippets]
    width = max((len(s["key"]) for s in snippets), default=0)
    rows = [row(s, t, width) for s, t in zip(snippets, filled)]
    r = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-no-custom", "-format", "i", "-p", "", "-matching", "fuzzy",
         "-kb-accept-alt", "", "-kb-custom-1", "Shift+Return",
         "-kb-move-end", "", "-kb-custom-2", "Control+e", "-kb-custom-3", "Control+Shift+e",
         "-theme", THEME, "-theme-str", """
            entry    { placeholder: "Search snippets…"; }
            mainbox  { children: [ inputbar, listview, textbox-keys ]; }
            textbox-keys { content: "Enter paste  ·  Shift+Enter copy  ·  Ctrl+E edit  ·  Esc close"; }
            listview { lines: 10; }
            element-icon { enabled: false; }
         """],
        input="\n".join(rows), capture_output=True, text=True)
    if r.returncode == 11:                    # Ctrl+E
        edit(FILE)
        return
    if r.returncode == 12:                    # Ctrl+Shift+E
        edit(LOCAL)
        return
    pick = r.stdout.strip()
    if not pick.isdigit() or int(pick) >= len(snippets):
        return
    s, text = snippets[int(pick)], filled[int(pick)]
    used(s["key"])
    if r.returncode == 10:                    # Shift+Enter: copy
        subprocess.run(["wl-copy", "--", text])
        notify(f"Copied “{s['key']}”")
    else:
        type_text(text)


if __name__ == "__main__":
    main()
