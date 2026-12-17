#!/usr/bin/env python3
"""System usage widget on the desktop (behind windows, top-right under the bar).

Concentric rings for CPU / memory / GPU with the CPU temperature in the middle, a list of the
same values beside them, a one-minute CPU graph, and network / disk / battery underneath.
Frosted glass like the rest of the desktop (Hyprland blur on layer namespace "sysmon").
Rings turn amber / red when something runs hot.

Hover it for two small buttons: minimize (compact pill with mini rings) and lock. Unlocked,
drag it anywhere; position, lock and minimized state are kept in ~/.local/state/sysmon-widget.json.
Runs as sysmon-widget.service.  Super+Shift+W shows/hides it (SIGUSR1).
Click it to open btop.  Everything is read from /proc and /sys once a second.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GLibUnix", "2.0")
import cairo  # noqa: E402,F401  (python-cairo: lets GTK hand Python a drawing context)

# only now is it safe to import the modules that use GTK
from window import Widget  # noqa: E402

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

if __name__ == "__main__":
    sys.exit(Widget().run([]))
