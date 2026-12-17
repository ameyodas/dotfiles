#!/usr/bin/env python3
"""Keyboard shortcuts window (Super+/).

A keyboard drawn from the active layout (labels come from xkbcommon, so AZERTY, Dvorak, ... show
their own letters) with every Hyprland shortcut on its key.

Look : the Super layer shows by default. The Super / Ctrl / Alt / Shift chips pick a layer, and so
       does holding the real modifiers. Pressing a key selects it; clicking one does too. Keys with
       shortcuts on other layers get a dot. Mouse buttons and keys that aren't on the drawn board
       (media keys, ...) are in the row under it. Search (Ctrl+F) lights up matching keys.
Edit : select a key, then Add / Edit / turn off / delete. The shortcut can be recorded (Hyprland
       is put in an empty "keycapture" submap meanwhile, so the combination reaches this window;
       Esc cancels) or typed. Saving writes ~/.config/hypr/keybinds.json and reloads Hyprland,
       with Undo. Binds that are code (modules/binds.lua) are shown but read-only.
Shape: the drawn board is ANSI, or ISO for layouts usually sold on ISO boards (gb, de, fr, ...);
       KEYBINDS_SHAPE=ansi|iso overrides.
Looks: a card like Spotlight (theme_css.LayerCard): the shared design values, the same rise-in, a click
       outside closes it.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Adw", "1")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with
from theme_css import Theme  # noqa: E402   the shared card and look
from widgets import CSS  # noqa: E402
from window import Window  # noqa: E402

APP_ID = "dev.ameyo.Keybinds"


class App(Gtk.Application):
    def __init__(self, shot=None, select=None):
        super().__init__(application_id=APP_ID + (".Shot" if shot else ""),
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self.shot = shot
        self.select = select

    def do_activate(self):
        if self.win:                        # Super+/ again: close (toggle)
            self.win.close()
            return
        self.theme = Theme(CSS)                       # the shared design values + this window's own CSS
        self.win = Window(self, self.shot)
        self.win.connect("destroy", lambda *_: self.quit())
        if self.select:
            kc = self.win.layout.by_name.get(self.select.lower())
            if kc in self.win.keys:
                self.win.selected = kc
                self.win.render()
        if TEST.get("query"):
            self.win.search.set_text(TEST["query"])
        if TEST.get("layer") is not None:
            for m, b in self.win.chip.items():
                b.set_active(m in TEST["layer"])
        if TEST.get("edit"):
            its = self.win.on_place(self.win.selected) if self.win.selected is not None else []
            self.win.edit(its[0] if its and its[0].source == "file" else "new")
        self.win.card.show() if self.win.card else self.win.present()
        if self.shot:
            GLib.timeout_add(900, self.win.shot, self.shot)


TEST = {}   # --shot only: --query TEXT, --layer SUPER,SHIFT, --edit

if __name__ == "__main__":
    shot = sel = None
    args = sys.argv[1:]
    if "--query" in args:
        TEST["query"] = args[args.index("--query") + 1]
    if "--layer" in args:
        TEST["layer"] = set(filter(None, args[args.index("--layer") + 1].upper().split(",")))
    TEST["edit"] = "--edit" in args
    if "--shot" in args:                    # --shot out.png [--select KEY]: render to a PNG and quit
        shot = os.path.abspath(args[args.index("--shot") + 1])
    if "--select" in args:
        sel = args[args.index("--select") + 1]
    sys.exit(App(shot, sel).run(sys.argv[:1]))
