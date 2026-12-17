#!/usr/bin/env python3
"""Character picker (Super+.): emoji, kaomoji, symbols and any Unicode character, as a grid.

  Emoji     every emoji by category, names and keywords from rofi-emoji's list; the dots on the
            right pick the skin tone (remembered); right-click an emoji for the other tones
  Kaomoji   kaomoji.tsv next to this file, by mood: add your own there
  Symbols   arrows, maths, currency, typography, keyboard keys, Greek, marks, box drawing
  Unicode   type a name: "degree", "section", "arrow right", "check"

  Type to search the tab. Enter puts it into the app you were in (pasted; your clipboard comes back),
  Shift+Enter copies it.
  Arrows move, Shift+Left/Right switch tab, Tab / Shift+Tab switch category, Esc or Super+. closes.
  Recently used come first in each tab.

Runs resident as char-picker.service so it opens instantly: Super+. sends it SIGUSR1.
State (recents, skin tone, last tab): ~/.local/state/char-picker.json.
"""
import os
import sys

# the shared code (desk/lib) is on the path before anything from it is imported
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))

# CHARS_PREVIEW=1 (see char_data.py): no layer shell, no keyboard grab
from char_data import PREVIEW  # noqa: E402  (no GTK in here)
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
if not PREVIEW:
    layer_shell.preload()

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GLibUnix", "2.0")

from picker import Picker  # noqa: E402  (imports GTK: only after the preamble above)

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

if __name__ == "__main__":
    Picker().run(None)
