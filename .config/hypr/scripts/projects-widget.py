#!/usr/bin/env python3
"""Projects launcher (Super+O): a blurred card in the middle of the screen, like the rofi menus.

Your git repos under ~/dev, most recently worked on first: name, folder · branch, how long ago,
and an amber "N changed" when there are uncommitted files. Type to filter (fuzzy, like rofi).

  Enter / click   open in Windsurf          Ctrl+T  terminal here
  Ctrl+B          Windsurf + terminal       Ctrl+E  show in Files
  Ctrl+C          copy path                 Esc / Super+O / click outside   close

Hover a row for the same actions as buttons. Runs resident as projects-widget.service so it
opens instantly: Super+O sends it SIGUSR1 (show / hide).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import signal
import subprocess
import threading
import time
import zlib

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GLibUnix", "2.0")
from gi.repository import Gdk, GLib, GLibUnix, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from theme_css import Theme, key_hints, popover_menu  # noqa: E402
from projects_lib import ROOT, ago, scan  # noqa: E402

HOME = os.path.expanduser("~")
EDITOR = "windsurf"
WIDTH = 520                   # same as the rofi project menu
ROWS = 8                      # rows visible before the list scrolls
ROW_H = 52
IDLE_CLOSE = 60               # open with no input for this long -> close (never keep the keyboard)
# tile colours per folder (same hues as the sysmon rings), picked by the parent folder's name
TINTS = [("rgba(107, 212, 250, 0.18)", "#9fe0ff"), ("rgba(176, 153, 252, 0.20)", "#c9bbff"),
         ("rgba(122, 227, 181, 0.18)", "#a6f0cf"), ("rgba(250, 184, 92, 0.18)", "#fcd29a")]
I_SEARCH, I_CODE, I_TERM, I_FOLDER, I_COPY = "\U0000fdaa", "\U0000ea77", "\U0000ebef", "\U0000eaad", "\U0000ea7a"

CSS = """
window.projects, window.projects.background {
  background: none; background-color: transparent; box-shadow: none; border: none;
}
.caption { color: @text2; font-size: 11px; font-weight: 500; font-feature-settings: "tnum"; }
.search { background: @fill; border-radius: var(--r-card); padding: 0 12px; min-height: 40px; }
.search-icon { font-family: "tabler-icons"; font-size: 17px; color: @text2; }
entry.search-entry {
  background: none; border: none; box-shadow: none; outline: none; color: @fg;
  font-size: 14px; caret-color: @fg; min-height: 38px; padding: 0;
}
entry.search-entry > text > placeholder { color: @text3; }
.row { border-radius: var(--r-card); padding: 7px 10px; }
.row.hover { background: @hover; }
.row.selected { background: @selected; }
.tile { min-width: 32px; min-height: 32px; border-radius: var(--r-chip); font-size: 12px; font-weight: 700; }
.name { font-size: 13px; font-weight: 600; }
.sub { color: @text3; font-size: 11px; }
.changed { color: @amber; font-size: 11px; }
.age { color: @text3; font-size: 11px; font-feature-settings: "tnum"; }
button.act {
  min-height: 20px; padding: 0 8px; border-radius: 999px; border: none; box-shadow: none; outline: none;
  background: @selected; color: @fg; font-size: 11px;
}
button.act:hover { background: @hover; color: @fg; }
.icon { font-family: "tabler-icons"; font-size: 16px; }
.empty { color: @text3; font-size: 12px; padding: 18px; }
.keys { color: @text3; font-size: 11px; }
.hairline { background-color: @line; min-height: 1px; }
.backdrop { background-color: rgba(0, 0, 0, 0.01); }
scrolledwindow, scrolledwindow > viewport { background: none; }
scrollbar slider { min-width: 4px; min-height: 24px; margin: 0; }
""" + "".join(f".tint{i} {{ background-color: {bg}; color: {fg}; }}\n" for i, (bg, fg) in enumerate(TINTS))


# ── data ─────────────────────────────────────────────────────────────────────
# scan() and ago() live in projects_lib.py (Start uses them too)


def initials(name):
    parts = [p for p in name.replace("_", "-").replace(".", "-").split("-") if p]
    return ((parts[0][0] + parts[1][0]) if len(parts) > 1 else name[:2]).upper()


def fuzzy(query, text):
    """Rofi-style fuzzy match: the query's characters appear in order."""
    it = iter(text)
    return all(ch in it for ch in query)


def app_env():
    """Our environment minus what only this launcher needs: the layer-shell preload (Electron
    apps like Windsurf open no window with it) and the GTK blur workaround."""
    env = {k: v for k, v in os.environ.items() if k != "GDK_WAYLAND_DISABLE"}   # LD_PRELOAD is ours again (layer_shell.forget)
    return env


def launch(*cmd):
    """Start an app in a scope of its own (it outlives a restart of this service), with a clean
    environment; reap it when it exits so no zombies pile up."""
    p = subprocess.Popen(["systemd-run", "--user", "--scope", "--quiet", "--collect", "--", *cmd],
                         env=app_env(), start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=p.wait, daemon=True).start()


# ── widgets ──────────────────────────────────────────────────────────────────

def label(text="", css=None, xalign=0.0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in (css or "").split():
        lab.add_css_class(c)
    return lab


def button(text, css, tip, cb):
    b = Gtk.Button(label=text, tooltip_text=tip, valign=Gtk.Align.CENTER, can_focus=False)
    for c in css.split():
        b.add_css_class(c)
    b.set_cursor(Gdk.Cursor.new_from_name("pointer"))
    b.connect("clicked", lambda *_: cb())
    return b


class Row(Gtk.Box):
    """One repo: tile, name, folder · branch (or the actions while hovered), age."""

    def __init__(self, app, repo):
        super().__init__(spacing=10, height_request=ROW_H)
        self.app, (self.path, t, branch, changed) = app, repo
        self.name = os.path.basename(self.path)
        rel = os.path.relpath(self.path, ROOT)
        parent = os.path.dirname(rel)
        self.haystack = f"{rel} {branch}".lower()
        self.add_css_class("row")
        self.set_cursor(Gdk.Cursor.new_from_name("pointer"))

        tint = f"tint{zlib.crc32(parent.encode()) % len(TINTS)}"
        self.append(label(initials(self.name), f"tile {tint}", xalign=0.5, valign=Gtk.Align.CENTER))
        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True, valign=Gtk.Align.CENTER)
        mid.append(label(self.name, "name", ellipsize=Pango.EllipsizeMode.END))
        self.below = Gtk.Stack(hhomogeneous=False, vhomogeneous=True,
                               transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150)
        info = Gtk.Box()
        info.append(label(" · ".join(x for x in (parent if parent != "." else "", branch) if x), "sub",
                          ellipsize=Pango.EllipsizeMode.END))
        if changed:
            info.append(label(f" · {changed} changed", "changed"))
        self.below.add_named(info, "info")
        acts = Gtk.Box(spacing=5)
        acts.append(button(f"{I_TERM}  Terminal", "act", "Terminal here (Ctrl+T)", self.terminal))
        acts.append(button(f"{I_CODE} + {I_TERM}", "act icon", "Windsurf + terminal (Ctrl+B)", self.both))
        acts.append(button(f"{I_FOLDER}  Files", "act", "Show in Files (Ctrl+E)", self.files))
        acts.append(button(I_COPY, "act icon", "Copy path (Ctrl+C)", self.copy))
        self.below.add_named(acts, "acts")
        mid.append(self.below)
        self.append(mid)
        self.age = label(ago(t), "age", valign=Gtk.Align.START, margin_top=2)
        self.append(self.age)
        self.set_tooltip_text(self.path.replace(HOME, "~"))

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self.hover(True))
        motion.connect("leave", lambda *_: self.hover(False))
        self.add_controller(motion)
        click = Gtk.GestureClick()
        click.connect("released", self.on_click)
        self.add_controller(click)
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)     # right-click: the same actions as a menu
        right.connect("released", lambda *_: self.app.menu_for(self))
        self.add_controller(right)

    def hover(self, on):
        (self.add_css_class if on else self.remove_css_class)("hover")
        self.below.set_visible_child_name("acts" if on else "info")

    def on_click(self, _g, _n, x, y):
        picked = self.pick(x, y, Gtk.PickFlags.DEFAULT)
        while picked is not None and picked is not self:
            if isinstance(picked, Gtk.Button):        # an action button handles its own click
                return
            picked = picked.get_parent()
        self.open()

    # actions: each closes the launcher, like picking from rofi
    def open(self):
        launch(EDITOR, self.path)
        self.app.close()

    def terminal(self):
        launch("kitty", "--directory", self.path, "--title", self.name)
        self.app.close()

    def both(self):
        launch(EDITOR, self.path)
        launch("kitty", "--directory", self.path, "--title", self.name)
        self.app.close()

    def files(self):
        launch("dolphin", self.path)
        self.app.close()

    def copy(self):
        subprocess.run(["wl-copy"], input=self.path, text=True, env=app_env())
        launch("notify-send", "-a", "Projects", "-i", "edit-copy", "-t", "2500", "-h", "string:x-canonical-private-synchronous:copied", "Copied path", self.path)
        self.app.close()


class Launcher(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.ProjectsLauncher")
        self.repos, self.rows, self.visible_rows = [], [], []
        self.selected, self.last_input, self.scanning = 0, 0, False
        self.menu = None

    def do_activate(self):
        self.hold()                                   # keep running while hidden
        # the shared look (~/.cache/theme/gtk4.css) with this widget's own CSS on top
        self.theme = Theme(CSS)
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("projects")
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "projects")
        LayerShell.set_layer(win, LayerShell.Layer.OVERLAY)
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.EXCLUSIVE)
        # no anchors: a card-sized surface, centred. Hyprland only blurs it (layer rule
        # "projects", like rofi) when the surface is the card, not the whole screen.
        self.win = win
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=WIDTH)
        self.card.add_css_class("card")
        win.set_child(self.card)

        # an invisible, unblurred surface under the card catches clicks outside it (closes, like rofi)
        back = Gtk.Window(application=self)
        back.add_css_class("projects")
        LayerShell.init_for_window(back)
        LayerShell.set_namespace(back, "projects-backdrop")
        LayerShell.set_layer(back, LayerShell.Layer.TOP)
        LayerShell.set_keyboard_mode(back, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(back, -1)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(back, edge, True)
        catcher = Gtk.Box(hexpand=True, vexpand=True)
        catcher.add_css_class("backdrop")             # 1% tint: GTK doesn't draw a fully empty window
        back.set_child(catcher)
        outside = Gtk.GestureClick()
        outside.connect("released", lambda *_: self.close())
        back.add_controller(outside)
        self.backdrop = back
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=10, margin_end=10,
                        margin_top=12, margin_bottom=10)
        self.card.append(inner)

        self.count = label("Projects", "caption", margin_start=6)
        inner.append(self.count)
        search = Gtk.Box(spacing=10)
        search.add_css_class("search")
        search.append(label(I_SEARCH, "search-icon"))
        self.entry = Gtk.Entry(placeholder_text="Search projects…", hexpand=True)
        self.entry.add_css_class("search-entry")
        self.entry.connect("changed", lambda *_: self.apply_filter())
        search.append(self.entry)
        inner.append(search)

        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         min_content_height=ROWS * (ROW_H + 16),
                                         max_content_height=ROWS * (ROW_H + 16))
        # room on the right for the overlay scrollbar, so it never sits on a row's age or buttons
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_end=12)
        self.empty = label("No matching projects", "empty", xalign=0.5)
        self.list.append(self.empty)
        self.scroll.set_child(self.list)
        inner.append(self.scroll)

        line = Gtk.Box(margin_start=6, margin_end=6)
        line.add_css_class("hairline")
        inner.append(line)
        inner.append(label(key_hints("Enter", "Windsurf", "Ctrl+Enter", "terminal", "right-click", "more", "Esc", "close"),
                           "keys", xalign=0.5, ellipsize=Pango.EllipsizeMode.END))

        # keys first (capture phase), so the search box only gets the typing
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        win.add_controller(keys)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda *_: self.touch())
        win.add_controller(motion)

        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
        GLib.timeout_add_seconds(5, self.idle_check)
        self.refresh()                                # warm the list so the first Super+O is instant

    # ── show / hide (Super+O)
    def toggle(self):
        self.close() if self.win.get_visible() else self.show()
        return True

    def show(self):
        self.theme.load()                             # a new wallpaper's colours
        self.entry.set_text("")
        self.apply_filter()
        self.select(0)
        self.touch()
        self.backdrop.present()
        self.win.present()
        # if the card didn't come up, don't leave its invisible catcher over the screen (it eats clicks)
        GLib.timeout_add(1500, lambda: (self.win.get_mapped() or self.backdrop.set_visible(False), False)[1])
        self.entry.grab_focus()
        self.refresh()                                # catch up on anything that changed since

    def close(self):
        self.win.set_visible(False)
        self.backdrop.set_visible(False)

    def touch(self):
        self.last_input = time.monotonic()

    def idle_check(self):
        if self.win.get_visible() and time.monotonic() - self.last_input > IDLE_CLOSE:
            self.close()
        return True

    # ── data
    def refresh(self):
        if self.scanning:
            return
        self.scanning = True

        def work():
            repos = scan()
            GLib.idle_add(self.show_repos, repos)
        threading.Thread(target=work, daemon=True).start()

    def show_repos(self, repos):
        self.scanning = False
        if repos == self.repos and self.rows:
            for row, repo in zip(self.rows, repos):      # only the ages move
                row.age.set_label(ago(repo[1]))
            return False
        cur = self.visible_rows[self.selected].path if self.selected < len(self.visible_rows) else None
        self.repos = repos
        for row in self.rows:
            self.list.remove(row)
        self.rows = [Row(self, r) for r in repos]
        for row in self.rows:
            self.list.append(row)
        n = len(repos)
        self.count.set_label(f"Projects · {n} repo{'s' if n != 1 else ''} in ~/dev")
        self.apply_filter()
        paths = [r.path for r in self.visible_rows]
        self.select(paths.index(cur) if cur in paths else 0)  # keep the selection across a rescan
        return False

    def apply_filter(self):
        q = self.entry.get_text().strip().lower().replace(" ", "")
        self.visible_rows = []
        for row in self.rows:
            match = fuzzy(q, row.haystack)
            row.set_visible(match)
            if match:
                self.visible_rows.append(row)
        self.empty.set_visible(not self.visible_rows)
        self.select(0)

    def select(self, i):
        n = len(self.visible_rows)
        self.selected = max(0, min(i, n - 1)) if n else 0
        for row in self.rows:
            row.remove_css_class("selected")
        if not n:
            return
        row = self.visible_rows[self.selected]
        row.add_css_class("selected")
        adj = self.scroll.get_vadjustment()
        ok, b = row.compute_bounds(self.list)
        if ok:
            top, bottom = b.get_y(), b.get_y() + b.get_height()
            if top < adj.get_value():
                adj.set_value(top)
            elif bottom > adj.get_value() + adj.get_page_size():
                adj.set_value(bottom - adj.get_page_size())

    def act(self, what):
        if self.selected < len(self.visible_rows):
            getattr(self.visible_rows[self.selected], what)()

    def menu_for(self, row):
        """Right-click (or the Menu key) on a project: every action, with its key."""
        if row in self.visible_rows:
            self.select(self.visible_rows.index(row))
        self.menu = popover_menu(row, [
            (I_CODE, "Open in Windsurf", row.open, "Enter"),
            (I_TERM, "Terminal here", row.terminal, "Ctrl+Enter"),
            (I_CODE, "Windsurf and a terminal", row.both, "Ctrl+B"),
            (I_FOLDER, "Show in Files", row.files, "Ctrl+E"),
            (I_COPY, "Copy path", row.copy, "Ctrl+C"),
        ])
        self.menu.connect("closed", lambda *_: setattr(self, "menu", None))

    def on_key(self, _c, keyval, _code, state):
        self.touch()
        if self.menu is not None:                     # the menu handles its own keys (Esc closes it)
            return False
        name = Gdk.keyval_name(keyval)
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        n = len(self.visible_rows)
        if name == "Escape":                          # clear the search first, then close
            if self.entry.get_text():
                self.entry.set_text("")
            else:
                self.close()
        elif name in ("Down", "Tab") or (ctrl and name in ("j", "n")):
            if n:
                self.select((self.selected + 1) % n)
        elif name in ("Up", "ISO_Left_Tab") or (ctrl and name in ("k", "p")):
            if n:
                self.select((self.selected - 1) % n)
        elif name in ("Page_Down", "Page_Up"):
            self.select(self.selected + (ROWS if name == "Page_Down" else -ROWS))
        elif name in ("Return", "KP_Enter"):
            self.act("terminal" if ctrl else "open")  # Ctrl+Enter: the alternative (a terminal there)
        elif name == "Menu" or (name == "F10" and state & Gdk.ModifierType.SHIFT_MASK):
            if self.selected < len(self.visible_rows):
                self.menu_for(self.visible_rows[self.selected])
        elif ctrl and name in ("t", "b", "e", "c"):
            self.act({"t": "terminal", "b": "both", "e": "files", "c": "copy"}[name])
        else:
            return False                              # typing goes to the search box
        return True


if __name__ == "__main__":
    Launcher().run(None)
