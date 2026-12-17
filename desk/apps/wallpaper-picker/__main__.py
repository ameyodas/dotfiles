#!/usr/bin/env python3
"""Wallpaper picker (Super+W): a card like Spotlight (theme_css.LayerCard) with your wallpapers as 16:9 tiles.

Left : search, All / Favorites, the grid (current wallpaper marked, favourites starred)
Right: big preview, name and size, the colour palette the desktop will get, and actions
Enter (or Apply) sets the selected wallpaper and recolours everything (walset); Esc closes.
Keys : type to search, arrows to move, Enter = apply, Esc = clear the search / close, Ctrl+D = favourite,
       Ctrl+R = shuffle, Delete = remove (press twice; it goes to the Trash), right-click = options.
Extra: Shuffle, Auto-rotate (off / 30 min / 1 h / 3 h / daily, via wallpaper-rotate.timer),
       Add from a file or from the clipboard image, Open folder.
Speed: runs resident (wallpaper-picker.service, --daemon); Super+W toggles it over D-Bus.
Looks: the shared design values (~/.cache/theme/gtk4.css); a click outside closes it.

  wallpaper-picker.py --random   apply a random wallpaper (favourites if you have 2+); used by the timer
"""
import os
import sys

# the shared helpers (theme_css, layer_shell) live in desk/lib; the dispatcher exports PYTHONPATH,
# this keeps running the folder directly working too
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "lib"))

# --random must stay cheap (it runs from a timer): it only needs the GTK-free library module
if __name__ == "__main__" and "--random" in sys.argv:
    from library import random_apply
    random_apply()
    sys.exit(0)

# order matters from here: gtk4-layer-shell has to be preloaded before GTK is imported anywhere,
# so the modules that import Gtk (tiles, window, app) are only imported after this preamble
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()
import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
import theme_css  # noqa: E402, F401   the shared card, footer and menu (imported by window/app)
layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

from app import App  # noqa: E402


if __name__ == "__main__":
    daemon = "--daemon" in sys.argv
    sys.exit(App(daemon=daemon).run([]))
