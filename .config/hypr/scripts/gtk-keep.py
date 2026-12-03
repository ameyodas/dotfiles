#!/usr/bin/env -S python3 -I
"""Put the rice's GTK window buttons (none) and font back after KDE rewrites them.

wal-qt.py applies the wallpaper's colour scheme; KDE's gtkconfig module (kded6) then rewrites
GTK's settings to pass the colours on, and on the way writes KWin's default window buttons
(icon:minimize,maximize,close) and its own font spelling into them. wal-qt.py starts this script
in the background right after: for a few seconds it puts back the values from the repo's seed/
files (the same ones setup.sh step 8 copies), in the files and in gsettings.

Only those keys are touched; everything else kded writes (colours, theme names) stays.
"""
import os
import subprocess
import time

HOME = os.path.expanduser("~")
SEED = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "seed")

# file (relative to ~ and to seed/) -> line prefixes whose seed line wins
KEYS = {
    ".config/gtk-3.0/settings.ini": ("gtk-decoration-layout=", "gtk-font-name="),
    ".config/gtk-4.0/settings.ini": ("gtk-decoration-layout=", "gtk-font-name="),
    ".config/xsettingsd/xsettingsd.conf": ("Gtk/DecorationLayout ",),
    ".gtkrc-2.0": ("gtk-font-name=",),
}
SECONDS = 15   # kded writes a moment after the scheme is applied, sometimes more than once


def seed_value(rel, prefix):
    with open(os.path.join(SEED, rel)) as f:
        return next((l.rstrip("\n") for l in f if l.startswith(prefix)), None)


def fix_file(rel, wanted):
    path = os.path.join(HOME, rel)
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except OSError:
        return False
    out = [next((w for p, w in wanted.items() if l.startswith(p)), l) for l in lines]
    if out == lines:
        return False
    with open(path, "w") as f:
        f.write("\n".join(out))
    return True


def gsetting(schema, key, value):
    try:
        cur = subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True, timeout=5).stdout.strip()
        if cur.strip("'") != value:
            subprocess.run(["gsettings", "set", schema, key, value], timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main():
    wanted = {rel: {p: v for p in prefixes if (v := seed_value(rel, p))} for rel, prefixes in KEYS.items()}
    gtk3 = wanted[".config/gtk-3.0/settings.ini"]
    layout = gtk3.get("gtk-decoration-layout=", "=:").split("=", 1)[1]
    font = gtk3.get("gtk-font-name=", "=SF Pro Text 10").split("=", 1)[1]
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        if any([fix_file(rel, w) for rel, w in wanted.items()]):
            subprocess.run(["pkill", "-HUP", "-x", "xsettingsd"])   # X11 apps re-read it
        gsetting("org.gnome.desktop.wm.preferences", "button-layout", layout)
        gsetting("org.gnome.desktop.interface", "font-name", font)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
