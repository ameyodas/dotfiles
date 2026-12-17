"""Paths, sizes, timings and icon glyphs shared by the island's modules (no GTK here)."""
import os
import subprocess

HOME = os.path.expanduser("~")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCK = os.path.join(RUNTIME, "island.sock")          # osd.py sends volume/brightness/messages here
WAL = f"{HOME}/.cache/wal/colors.json"
ART_CACHE = f"{HOME}/.cache/island/art"
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

SURF_W, SURF_H = 640, 200     # the transparent surface; the pill is drawn inside it
TOP = 10                      # same as waybar's margin-top, so the resting pill sits in the bar
REST_H = 28                   # waybar's height
FONT = "SF Pro Text"
ICON_FONT = "tabler-icons"

OSD_SECS, NOTE_SECS, NOTE_CRIT_SECS, TRACK_SECS = 1.6, 5.0, 9.0, 3.5
HOVER_DELAY, LEAVE_DELAY = 0.30, 0.25


GLYPH = {"volume": "", "volume-low": "", "volume-mute": "", "brightness": "",
         "music": "", "prev": "", "next": "", "play": "", "pause": "", "bell": ""}
# swayosd-style icon names that callers pass with messages
ICON_NAMES = {"object-select-symbolic": "", "window-close-symbolic": "",
              "dialog-warning-symbolic": "", "caffeine-cup-empty": "", "caffeine-cup-full": "",
              "display-brightness-symbolic": ""}


def run(*cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
