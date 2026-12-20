#!/usr/bin/env python3
"""Snippets, shorthands, generators and transforms (Super+;): a card like the clipboard's; Enter pastes into the app you were in.

Left : search, group chips (All · Snippets · Shorthands · Generators · Transforms; Ctrl+Tab switches) and the list,
       recently used first.
Right: exactly what will be typed, placeholders filled in ({date}, {clip}, {branch}...); edit it first
       if you like (Ctrl+E). A generator shows its value (secrets hidden until you reveal them; Ctrl+R
       makes a new one); "cmd" gives a box for a command whose output gets pasted. A transform shows its
       input (the clipboard, or the selected text: Ctrl+L) and the result; rows show each result live.
Keys : type to search, Up/Down, Enter = paste, Shift+Enter = copy, Ctrl+Shift+E = open the file it's in,
       Esc = back / clear the search / close. Super+; again or a click outside closes it.
What : data.py (the files, the fish shorthands, the generators), transforms.py.
Speed: runs resident (snippets.service, started with --daemon); Super+; only shows/hides the ready
       card over D-Bus.
  desk snippets              the card
  desk snippets KEY          type that one straight away (for binding one to its own key)
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import data  # noqa: E402

if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):      # desk snippets KEY: no window
    s, text = data.by_key(sys.argv[1])
    if s and text:
        data.used(data.rid(s))
        data.type_text(text, s.get("sensitive", False))
    sys.exit(0)

import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gio, Gtk  # noqa: E402

from theme_css import Theme  # noqa: E402   the shared design values
layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

from style import CSS  # noqa: E402
from window import Window  # noqa: E402

APP_ID = "dev.ameyo.Snippets"


class App(Gtk.Application):
    def __init__(self, daemon=False):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self.daemon = daemon
        self.theme = None

    def load_css(self):
        if self.theme is None:
            self.theme = Theme(CSS)
        self.theme.load()

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()                       # stay resident when the card is hidden
        self.load_css()
        self.win = Window(self)           # build once; opening is then instant
        self.win.set_hide_on_close(True)

    def do_activate(self):
        if self.daemon:                   # started by the service: stay hidden
            self.daemon = False
            return
        if self.win.get_visible():        # Super+; again: hide
            self.win.close()
            return
        self.load_css()
        try:
            out = data.sh("hyprctl", "-j", "activewindow")
            self.win.prev_addr = json.loads(out or "{}").get("address", "")
        except ValueError:
            self.win.prev_addr = ""
        self.win.open()


if __name__ == "__main__":
    sys.exit(App(daemon="--daemon" in sys.argv).run(sys.argv[:1]))
