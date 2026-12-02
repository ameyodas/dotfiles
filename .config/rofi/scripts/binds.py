#!/usr/bin/env python3
# The Hyprland keybinds, for the shortcut cheat sheet (keybinds.sh, Super+/), the command
# palette (palette.py) and the keyboard window (hypr/scripts/keybinds-ui.py).
#
# Where binds come from:
#   ~/.config/hypr/keybinds.json      the plain ones (a command or a dispatcher): editable data,
#                                     read by hypr/modules/binds.lua, written by the keyboard window
#   ~/.config/hypr/modules/binds.lua  the few that are code (Lua functions, the workspace loop, Hex)
# Every bind carries a description, so `hyprctl binds -j` (live, both kinds) is what's read here;
# keybinds.json is the fallback when Hyprland isn't answering.
#
#   binds.py                cheat-sheet rows (Pango markup)
#   binds.py --tsv          key \t label \t description \t runnable (1/0), one per bind
import html
import json
import os
import re
import subprocess
import sys

DATA = os.path.expanduser("~/.config/hypr/keybinds.json")
CODE = os.path.expanduser("~/.config/hypr/modules/binds.lua")

# modifier order used everywhere a key combination is written out (palette.lua's canon() matches)
MODS = [("SUPER", 64), ("CTRL", 4), ("ALT", 8), ("SHIFT", 1)]
ALIASES = {"CONTROL": "CTRL", "WIN": "SUPER", "LOGO": "SUPER", "MOD4": "SUPER", "META": "SUPER", "MOD1": "ALT"}

NAMES = {"return": "Enter", "space": "Space", "escape": "Esc", "left": "←", "right": "→", "up": "↑",
         "down": "↓", "mouse:272": "Left drag", "mouse:273": "Right drag", "mouse_down": "Scroll down",
         "mouse_up": "Scroll up", "mouse:278": "Mouse back", "mouse:277": "Mouse forward",
         "period": ".", "comma": ",", "slash": "/", "grave": "`", "print": "Print", "tab": "Tab",
         "backspace": "Backspace", "delete": "Delete", "minus": "-", "equal": "=", "semicolon": ";",
         "apostrophe": "'", "bracketleft": "[", "bracketright": "]", "backslash": "\\",
         "xf86audiomute": "Mute key", "xf86audiolowervolume": "Volume down key",
         "xf86audioraisevolume": "Volume up key", "xf86audioplay": "Play key",
         "xf86monbrightnessdown": "Brightness down key", "xf86monbrightnessup": "Brightness up key"}


def parse(keys):
    """'SUPER + SHIFT + F' -> ({'SUPER', 'SHIFT'}, 'F')"""
    parts = [p.strip() for p in str(keys).split("+")]
    # "SUPER + +" style (the plus key) isn't used; an empty last part means a trailing '+'
    mods, key = set(), ""
    for p in parts:
        u = ALIASES.get(p.upper(), p.upper())
        if u in dict(MODS):
            mods.add(u)
        elif p:
            key = p
    return mods, key


def join(mods, key):
    return " + ".join([m for m, _ in MODS if m in mods] + [key])


def canonical(keys):
    """One spelling per combination, for matching: 'SUPER + SHIFT + f'."""
    mods, key = parse(keys)
    return join(mods, key.lower())


def from_mask(mask, key):
    return join({m for m, bit in MODS if mask & bit}, key)


def key_label(keys):
    mods, key = parse(keys)
    k = NAMES.get(key.lower(), key.upper() if len(key) == 1 else key)
    return " + ".join([m.capitalize() if m != "CTRL" else "Ctrl" for m, _ in MODS if m in mods] + [k])


# --- keybinds.json ------------------------------------------------------------------------------

def load(path=DATA):
    with open(path) as f:
        return json.load(f)


def save(data, path=DATA):
    """One bind per line, a blank line between groups: readable and diff-friendly."""
    order = ["keys", "desc", "group", "exec", "dsp", "arg", "opts", "enabled"]
    lines, last = [], None
    for b in data["binds"]:
        b = {k: b[k] for k in order if k in b} | {k: v for k, v in b.items() if k not in order}
        if last is not None and b.get("group") != last:
            lines.append("")
        last = b.get("group")
        lines.append("    " + json.dumps(b, ensure_ascii=False) + ",")
    if lines:
        lines[-1] = lines[-1].rstrip(",")
    head = {k: v for k, v in data.items() if k != "binds"}
    out = "{\n"
    for k, v in head.items():
        out += f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n"
    out += '  "binds": [\n' + "\n".join(l if l else "" for l in lines) + "\n  ]\n}\n"
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(out)
    os.replace(tmp, path)


# --- live binds -----------------------------------------------------------------------------------

def live(submap=""):
    """Binds Hyprland has right now: [{keys, canon, desc, mouse, release, locked, repeat, dispatcher}]."""
    out = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True, timeout=2).stdout
    rows = []
    for b in json.loads(out):
        if b.get("submap", "") != submap:
            continue
        key = b["key"] or (f"code:{b['keycode']}" if b.get("keycode") else "")
        keys = from_mask(b["modmask"], key)
        rows.append({"keys": keys, "canon": canonical(keys), "desc": b.get("description") or "",
                     "mouse": b.get("mouse", False), "release": b.get("release", False),
                     "locked": b.get("locked", False), "repeat": b.get("repeat", False),
                     "dispatcher": b.get("dispatcher", "")})
    return rows


def _from_file():
    rows = []
    for b in load().get("binds", []):
        if b.get("enabled", True):
            rows.append({"keys": b["keys"], "canon": canonical(b["keys"]), "desc": b.get("desc", ""),
                         "mouse": bool(b.get("opts", {}).get("mouse")), "release": False, "locked": False,
                         "repeat": False, "dispatcher": b.get("dsp") or "exec_cmd"})
    return rows


def binds():
    """[(canonical key, label, description, runnable)] in bind order, one per key combination.
    Not runnable from the palette: mouse binds, hold-to-talk (a release bind on the same key)
    and Hex's global shortcuts."""
    try:
        rows = live()
    except Exception:
        rows = _from_file()
    held = {r["canon"] for r in rows if r["release"]}
    seen, out = set(), []
    for r in rows:
        if r["release"] or r["canon"] in seen:
            continue
        seen.add(r["canon"])
        runnable = not (r["mouse"] or "mouse" in r["canon"] or "global" in r["dispatcher"]
                        or r["canon"] in held)
        out.append((r["canon"], key_label(r["keys"]), r["desc"] or r["dispatcher"], runnable))
    return out


if __name__ == "__main__":
    rows = binds()
    if "--tsv" in sys.argv:
        for raw, label, desc, run in rows:
            print(f"{raw}\t{label}\t{desc}\t{int(run)}")
        sys.exit()
    shown, ws = [], False
    for raw, label, desc, _ in rows:
        if re.fullmatch(r"SUPER( \+ SHIFT)? \+ \d", raw):   # workspace keys: one row each for 1 … 0
            if not ws:
                ws = True
                shown.append(("Super + 1 … 0", "Go to workspace 1–10"))
                shown.append(("Super + Shift + 1 … 0", "Move window to workspace 1–10"))
            continue
        shown.append((label, desc))
    for k, d in shown:
        print(f'<span font_family="JetBrainsMono Nerd Font Propo" size="small">{html.escape(k)}</span>'
              f'   <span alpha="70%">{html.escape(d)}</span>')
