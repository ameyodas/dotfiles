#!/usr/bin/env python3
"""Hot corners: push the pointer into a screen corner and rest there briefly to run a keybind.

  top-left      workspace overview      (Super+Ctrl+Up)
  top-right     notification centre     (Super+N)
  bottom-left   launcher                (Super+Space)
  bottom-right  nothing

Change the table below to move them; each corner runs a keybind (keybinds.json or binds.lua) exactly as
pressing it would (through hypr/modules/palette.lua), so a corner and its key never drift apart.

Each corner is an invisible 2x2 px layer surface, so nothing runs until the pointer touches it.
They sit on the "top" layer: a fullscreen window covers them, so they never fire in games or
videos. Waybar starts 10px below the top edge, so they don't overlap the bar's buttons.
Runs as hot-corners.service; the command palette's "Hot corners" entry turns it off and on.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import subprocess  # noqa: E402
import time  # noqa: E402

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with
from desklib import setting  # noqa: E402   ~/.config/desk/config.toml

# [hot_corners] in ~/.config/desk/config.toml: corner -> keybind (any spelling: "SUPER + N" =
# "super + n"), "exec:<command>", or "" for off; plus dwell_ms and cooldown
CORNERS = {c: setting("hot_corners", c, d) or None for c, d in (
    ("top-left", "SUPER + CTRL + up"),
    ("top-right", "SUPER + N"),
    # Spotlight (its toggle; Super+Space is a keybind, but exec: needs no palette round trip)
    ("bottom-left", "exec:~/.local/bin/spotlight"),
    ("bottom-right", ""),
)}
DWELL_MS = setting("hot_corners", "dwell_ms", 150)   # rest this long in the corner; just passing through does nothing
SIZE = 2                          # px
COOLDOWN = setting("hot_corners", "cooldown", 1.0)   # s after firing before the same corner can fire again


def run_bind(keys):
    if keys.startswith("exec:"):
        cmd = ["sh", "-c", keys[len("exec:"):]]
    else:
        cmd = ["hyprctl", "dispatch", f'require("modules.palette").run("{keys}")']
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


class Corner:
    def __init__(self, app, monitor, name, keys):
        self.keys, self.timer, self.fired_at = keys, None, 0.0
        win = Gtk.ApplicationWindow(application=app)
        win.add_css_class("hot-corner")
        win.set_default_size(SIZE, SIZE)
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "hot-corner")
        LayerShell.set_layer(win, LayerShell.Layer.TOP)
        LayerShell.set_monitor(win, monitor)
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(win, -1)            # the real corner, not below the bar
        vert, horiz = name.split("-")
        LayerShell.set_anchor(win, getattr(LayerShell.Edge, vert.upper()), True)
        LayerShell.set_anchor(win, getattr(LayerShell.Edge, horiz.upper()), True)
        box = Gtk.Box(width_request=SIZE, height_request=SIZE)
        win.set_child(box)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self.on_enter)
        motion.connect("leave", self.on_leave)
        box.add_controller(motion)
        win.present()
        self.win = win

    def on_enter(self, *_):
        # What opens can briefly cover the corner (the notification centre does), which reads as
        # leaving and re-entering it: ignore that, or the second "entry" would close it again.
        if self.timer is None and time.monotonic() - self.fired_at > COOLDOWN:
            self.timer = GLib.timeout_add(DWELL_MS, self.fire)

    def on_leave(self, *_):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None

    def fire(self):
        self.timer, self.fired_at = None, time.monotonic()
        run_bind(self.keys)
        return False

    def destroy(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
        self.win.destroy()


class HotCorners(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.HotCorners")
        self.corners = []

    def do_activate(self):
        prov = Gtk.CssProvider()
        prov.load_from_string("window.hot-corner, window.hot-corner > * { background: transparent; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.hold()                                       # keep running with no monitors attached
        mons = Gdk.Display.get_default().get_monitors()
        mons.connect("items-changed", lambda *_: GLib.timeout_add(500, self.build))
        self.build()

    def build(self):
        for c in self.corners:
            c.destroy()
        mons = Gdk.Display.get_default().get_monitors()
        self.corners = [Corner(self, mons.get_item(i), name, keys)
                        for i in range(mons.get_n_items())
                        for name, keys in CORNERS.items() if keys]
        return False


if __name__ == "__main__":
    HotCorners().run([])
