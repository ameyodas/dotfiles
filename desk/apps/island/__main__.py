#!/usr/bin/env python3
"""Dynamic island: one pill at the top centre of the bar that changes shape for what is happening.

  rest           the focused window's title (it replaces waybar's centre module); while music
                 plays, the album art and moving bars sit on either side of it
  hover          (while a player is open) grows into a now-playing card: art, title, artist,
                 progress, previous / play-pause / next
  song change    shows the new song for a few seconds
  volume, brightness, palette and caffeine messages
                 a slider / short message (desk/actions/osd.py sends them here)
  notification   app, summary and body for a few seconds; click opens the notification centre,
                 right-click dismisses it. swaync still keeps every notification in its centre;
                 while the island runs, its own pop-ups are switched off with an inhibitor.

Everything is drawn with cairo on one fixed-size transparent layer surface, so the pill can
morph smoothly (spring animation) without resizing the surface. Only the pill takes clicks.
Colours come from the pywal palette and follow the wallpaper.
Runs as island.service; desk/apps/island.py on/off switches between it and the old setup.
"""
import os
import subprocess
import sys


# --- desk island on | off | toggle | status: the island on or off. Off is exactly the setup from
# before the island: waybar's centre window title, swayosd pop-ups for volume/brightness, swaync's
# own pop-ups. While it's on, waybar runs with config-island.jsonc (the normal config minus the
# centre module), through a systemd drop-in that only exists while the island is on.
UNITS = os.path.expanduser("~/.config/systemd/user")
DROPIN = os.path.join(UNITS, "waybar.service.d", "island.conf")


def island_switch(cmd):
    def ctl(*a):
        subprocess.run(["systemctl", "--user", *a], capture_output=True)

    def is_on():
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", "island.service"]).returncode == 0

    if cmd == "status":
        print("on" if is_on() else "off")
        return
    if cmd == "toggle":
        cmd = "off" if is_on() else "on"
    if cmd == "on":
        # the unit lives in this repo (wherever it is), linked like every other unit
        repo_unit = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..",
                                                  ".config", "systemd", "user", "island.service"))
        link = os.path.join(UNITS, "island.service")
        if os.path.lexists(link):
            os.unlink(link)
        os.symlink(repo_unit, link)
        os.makedirs(os.path.dirname(DROPIN), exist_ok=True)
        with open(DROPIN, "w") as f:
            f.write("# written by `desk island on`; `desk island off` removes it\n[Service]\nExecStart=\n"
                    "ExecStart=/usr/bin/waybar -c %h/.config/waybar/config-island.jsonc\n")
        ctl("daemon-reload")
        ctl("enable", "--now", "island.service")
        ctl("restart", "waybar.service")
    elif cmd == "off":
        for f in (DROPIN,):
            if os.path.exists(f):
                os.unlink(f)
        try:
            os.rmdir(os.path.dirname(DROPIN))
        except OSError:
            pass
        ctl("stop", "island.service")
        # not `systemctl disable`: that would also delete the unit's symlink into the dotfiles repo
        wants = os.path.join(UNITS, "graphical-session.target.wants", "island.service")
        if os.path.lexists(wants):
            os.unlink(wants)
        ctl("daemon-reload")
        subprocess.run(["swaync-client", "-Ir", "island"], capture_output=True)
        ctl("restart", "waybar.service")
    else:
        sys.exit("usage: desk island [on|off|toggle|status]   (no argument: run the island itself)")


if __name__ == "__main__" and len(sys.argv) > 1:   # before GTK loads: the palette asks for the status often
    island_switch(sys.argv[1])
    sys.exit()


sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("PangoCairo", "1.0")

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

from app import Island  # noqa: E402   (only after the GTK preamble above)
from config import SOCK  # noqa: E402

if __name__ == "__main__":
    app = Island()
    try:
        app.run([])
    finally:
        try:
            os.unlink(SOCK)
        except OSError:
            pass
