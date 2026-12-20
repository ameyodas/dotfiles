#!/usr/bin/env python3
"""Clipboard manager (Super+V): macOS-style history with a preview/edit pane.

Left : search + cliphist history (text rows, image thumbnails)
Right: preview of the selected entry - text is editable (edits are copied as-is,
       history isn't changed), images are shown large - plus info and actions.
Keys : type to search, Up/Down to move, Enter = Paste into the previous app,
       Shift+Enter = Copy only, Delete = remove, Ctrl+P = pin / unpin, Ctrl+E = edit, Ctrl+O = open link/path,
       right-click = options, Esc = back / clear the search / close. Super+V again or a click outside closes it.
Pins : pinned entries sit at the top with a pin and are kept apart from cliphist (pins.py), so
       Clear all, the history limit and reboots never touch them; unpinning puts one back in the history.
Extras: All/Pinned/Text/Images/Links/Colours/Errors filter chips, Open (links -> browser, paths -> Dolphin),
       Send to phone (KDE Connect), Text from image (OCR into the editor), Clear all (press twice).
Smart : each entry knows what it is (link, colour, path, git commit, error, email: icon in the
       list) and offers what fits under the preview: QR code, Copy as RGB/HSL, Show in folder,
       Show commit, ... plus Ask Claude (Ctrl+K): explain, fix, translate, shorten, reply.
       Same detection and actions as the copy notifications (clip-actions.py).
Speed: runs resident (clipboard-manager.service, started with --daemon); Super+V only
       shows/hides the ready window over D-Bus, and new history is added on each open.
Looks: a card like Spotlight (theme_css.LayerCard): the shared design values (~/.cache/theme/gtk4.css).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gio, Gtk  # noqa: E402

# type detection and actions shared with the copy notifications (clip-actions.py)
import detect  # noqa: E402,F401
from theme_css import Theme  # noqa: E402   the shared design values
layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

from history import run  # noqa: E402
from style import CSS  # noqa: E402
from window import Window  # noqa: E402

APP_ID = "dev.ameyo.ClipboardManager"


class App(Gtk.Application):
    def __init__(self, daemon=False):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self.daemon = daemon
        self.theme = None

    def load_css(self):
        """The shared design values + this card's CSS; cheap, so it runs on every open (a new
        wallpaper's colours show up next time)."""
        if self.theme is None:
            self.theme = Theme(CSS)
        self.theme.load()

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()                       # stay resident when the window is hidden
        self.load_css()
        self.win = Window(self)           # build once; opening is then instant
        self.win.set_hide_on_close(True)

    def do_activate(self):
        if self.daemon:                   # started by the service: stay hidden
            self.daemon = False
            return
        if self.win.get_visible():        # Super+V again: hide (toggle)
            self.win.close()
            return
        self.load_css()
        try:
            active = json.loads(run(["hyprctl", "-j", "activewindow"]) or b"{}")
            self.win.prev_addr = active.get("address", "")
        except Exception:
            self.win.prev_addr = ""
        self.win.open()


if __name__ == "__main__":
    sys.exit(App(daemon="--daemon" in sys.argv).run(sys.argv[:1]))
