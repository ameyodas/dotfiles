#!/usr/bin/env python3
"""Projects launcher (Super+O): a blurred card in the middle of the screen, like the rofi menus.

Your git repos under ~/dev, most recently worked on first: name, folder · branch, how long ago,
and an amber "N changed" when there are uncommitted files. Type to filter (fuzzy, like rofi).

  Enter / click   open in Windsurf          Ctrl+T  terminal here
  Ctrl+B          Windsurf + terminal       Ctrl+E  show in Files
  Ctrl+C          copy path                 Esc / Super+O / click outside   close

Hover a row for the same actions as buttons. Runs resident as projects-widget.service so it
opens instantly: Super+O sends it SIGUSR1 (show / hide). The rofi picker is on Super+Shift+O.
"""
import os
import sys

# gtk4-layer-shell has to be loaded before libwayland-client: re-exec with it preloaded.
LS = "/usr/lib/libgtk4-layer-shell.so"
if "libgtk4-layer-shell" not in os.environ.get("LD_PRELOAD", "") and os.path.exists(LS):
    os.environ["PROJECTS_LD_PRELOAD"] = os.environ.get("LD_PRELOAD", "")   # what the apps we open get back
    os.environ["LD_PRELOAD"] = (LS + " " + os.environ.get("LD_PRELOAD", "")).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)
# GTK 4.24 + Hyprland: an empty background-effect would switch off the layer blur
os.environ.setdefault("GDK_WAYLAND_DISABLE", "ext_background_effect_manager_v1")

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

HOME = os.path.expanduser("~")
ROOT = os.path.realpath(os.path.join(HOME, "dev"))
EDITOR = "windsurf"
WIDTH = 520                   # same as the rofi project menu
ROWS = 8                      # rows visible before the list scrolls
ROW_H = 52
IDLE_CLOSE = 60               # open with no input for this long -> close (never keep the keyboard)
# tile colours per folder (same hues as the sysmon rings), picked by the parent folder's name
TINTS = [("rgba(107, 212, 250, 0.18)", "#9fe0ff"), ("rgba(176, 153, 252, 0.20)", "#c9bbff"),
         ("rgba(122, 227, 181, 0.18)", "#a6f0cf"), ("rgba(250, 184, 92, 0.18)", "#fcd29a")]
I_SEARCH, I_CODE, I_TERM, I_FOLDER, I_COPY = "\U000F0349", "\U000F0A1E", "\U000F018D", "\U000F024B", "\U000F018F"

CSS = """
window.projects, window.projects.background {
  background: none; background-color: transparent; box-shadow: none; border: none;
}
.card {
  background-color: rgba(0, 0, 0, 0.14);          /* same as the rofi theme: the blur does the rest */
  border: 1px solid rgba(255, 255, 255, 0.20);
  border-radius: 18px;
  color: #ffffff;
  font-family: "SF Pro Text";
}
.caption { color: rgba(255, 255, 255, 0.50); font-size: 11px; font-weight: 500; font-feature-settings: "tnum"; }
.search { background: rgba(255, 255, 255, 0.07); border-radius: 12px; padding: 0 12px; min-height: 40px; }
.search-icon { font-family: "JetBrainsMono Nerd Font Mono"; font-size: 15px; color: rgba(255, 255, 255, 0.55); }
entry.search-entry {
  background: none; border: none; box-shadow: none; outline: none; color: #ffffff;
  font-size: 14px; caret-color: #ffffff; min-height: 38px; padding: 0;
}
entry.search-entry > text > placeholder { color: rgba(255, 255, 255, 0.38); }
.row { border-radius: 12px; padding: 7px 10px; }
.row.hover { background: rgba(255, 255, 255, 0.06); }
.row.selected { background: rgba(255, 255, 255, 0.12); }
.tile { min-width: 32px; min-height: 32px; border-radius: 10px; font-size: 12px; font-weight: 700; }
.name { font-size: 13px; font-weight: 600; }
.sub { color: rgba(255, 255, 255, 0.45); font-size: 11px; }
.changed { color: #fbb85c; font-size: 11px; }
.age { color: rgba(255, 255, 255, 0.45); font-size: 11px; font-feature-settings: "tnum"; }
button.act {
  min-height: 20px; padding: 0 8px; border-radius: 999px; border: none; box-shadow: none; outline: none;
  background: rgba(255, 255, 255, 0.10); color: rgba(255, 255, 255, 0.88); font-size: 11px;
}
button.act:hover { background: rgba(255, 255, 255, 0.22); color: #ffffff; }
.icon { font-family: "JetBrainsMono Nerd Font Mono"; }
.empty { color: rgba(255, 255, 255, 0.45); font-size: 12px; padding: 18px; }
.keys { color: rgba(255, 255, 255, 0.42); font-size: 10.5px; }
.hairline { background-color: rgba(255, 255, 255, 0.09); min-height: 1px; }
.backdrop { background-color: rgba(0, 0, 0, 0.01); }
scrolledwindow, scrolledwindow > viewport { background: none; }
scrollbar slider { min-width: 4px; min-height: 24px; margin: 0; }
""" + "".join(f".tint{i} {{ background-color: {bg}; color: {fg}; }}\n" for i, (bg, fg) in enumerate(TINTS))


# ── data ─────────────────────────────────────────────────────────────────────

def scan():
    """[(path, last activity epoch, branch, changed files)], newest first. Same rule as the
    rofi picker: .git/index changes on most git activity (HEAD when there's no index yet)."""
    try:
        out = subprocess.run(["fd", "-H", "-t", "d", "^\\.git$", ROOT, "--max-depth", "4",
                              "--exclude", "node_modules"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    repos = []
    for g in out.split():
        g = g.rstrip("/")
        t = 0
        for f in ("index", "HEAD"):
            try:
                t = os.stat(os.path.join(g, f)).st_mtime
                break
            except OSError:
                pass
        try:
            with open(os.path.join(g, "HEAD")) as f:
                head = f.read().strip()
            branch = head.removeprefix("ref: refs/heads/") if head.startswith("ref:") else "detached"
        except OSError:
            branch = "?"
        repos.append([g[: -len("/.git")], t, branch, 0])
    repos.sort(key=lambda r: -r[1])
    for r in repos:
        try:
            # GIT_OPTIONAL_LOCKS=0: never rewrite .git/index, whose mtime is the recency signal
            st = subprocess.run(["git", "-C", r[0], "status", "--porcelain"], capture_output=True, text=True,
                                timeout=3, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
            r[3] = len([ln for ln in st.stdout.splitlines() if ln.strip()])
        except (OSError, subprocess.TimeoutExpired):
            pass
    return [tuple(r) for r in repos]


def ago(t):
    s = max(0, time.time() - t)
    for size, unit in ((86400 * 365, "y"), (86400 * 30, "mo"), (86400, "d"), (3600, "h"), (60, "m")):
        if s >= size:
            return f"{int(s // size)}{unit}"
    return "now"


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
    env = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "GDK_WAYLAND_DISABLE", "PROJECTS_LD_PRELOAD")}
    if os.environ.get("PROJECTS_LD_PRELOAD"):
        env["LD_PRELOAD"] = os.environ["PROJECTS_LD_PRELOAD"]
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
                               transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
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
        launch("notify-send", "-a", "Projects", "-i", "folder-development", "Copied path", self.path)
        self.app.close()


class Launcher(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.ProjectsLauncher")
        self.repos, self.rows, self.visible_rows = [], [], []
        self.selected, self.last_input, self.scanning = 0, 0, False

    def do_activate(self):
        self.hold()                                   # keep running while hidden
        prov = Gtk.CssProvider()
        prov.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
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
        self.entry = Gtk.Entry(placeholder_text="Search projects", hexpand=True)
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
        inner.append(label("Enter  Windsurf    ⌃T  terminal    ⌃B  both    ⌃E  files    ⌃C  copy path    Esc  close",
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
        self.entry.set_text("")
        self.apply_filter()
        self.select(0)
        self.touch()
        self.backdrop.present()
        self.win.present()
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

    def on_key(self, _c, keyval, _code, state):
        self.touch()
        name = Gdk.keyval_name(keyval)
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        n = len(self.visible_rows)
        if name == "Escape":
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
            self.act("open")
        elif ctrl and name in ("t", "b", "e", "c"):
            self.act({"t": "terminal", "b": "both", "e": "files", "c": "copy"}[name])
        else:
            return False                              # typing goes to the search box
        return True


if __name__ == "__main__":
    Launcher().run(None)
