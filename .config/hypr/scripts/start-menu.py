#!/usr/bin/env python3
"""Start (tap Super): a glass card for picking up where you left off. Spotlight (Super+Space) is
for typing; Start is for looking.

  Pinned        twelve apps: the ones you pinned, then the ones you open most (the same history
                as Spotlight's Apps tab, ~/.cache/rofi3.druncache). 1-9 open the first nine.
  All apps      every app by category (from its .desktop file); a dot marks apps installed this week
  Projects      the three repos under ~/dev you touched last (Super+O has them all)
  Recent files  what you opened last (~/.local/share/recently-used.xbel)

  Typing a letter turns Start into Spotlight with that letter typed (">" opens its Actions tab).
  Enter opens, Ctrl+Enter the alternative (a project's terminal, a file's folder), right-click or
  the Menu key the options (pin, the app's own actions, open on a workspace, hide, its package).
  Arrows move, Shift+Left/Right switch category, Esc goes back / closes, so does Super again.

Runs resident as start-menu.service so it opens instantly: the Super tap (hypr/modules/binds.lua)
sends it SIGUSR1. Pins and hidden apps: ~/.local/state/start-menu.json.
"""
import os
import sys

# START_PREVIEW=home|all|menu: a plain window that opens at once (for checking the design, e.g.
# under GDK_BACKEND=broadway); no layer shell, no keyboard grab.
PREVIEW = os.environ.get("START_PREVIEW", "")
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
if not PREVIEW:
    layer_shell.preload()

import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import signal  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from urllib.parse import unquote, urlparse  # noqa: E402

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GLibUnix", "2.0")
gi.require_version("GioUnix", "2.0")
from gi.repository import Gdk, Gio, GioUnix, GLib, GLibUnix, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from theme_css import Theme  # noqa: E402
from projects_lib import ROOT, ago, scan  # noqa: E402

HOME = os.path.expanduser("~")
WIDTH = 680                   # same as Spotlight
TOP = 200                     # distance from the bar; Spotlight sits at the same spot (rofi/scripts/spotlight.sh)
COLS, PINNED = 6, 12
RECENT = 3                    # projects and files shown
NEW_DAYS = 7                  # "new" dot on apps installed this recently
IDLE_CLOSE = 60               # open with no input for this long -> close (never keep the keyboard)
EDITOR = "windsurf"
HISTORY = f"{HOME}/.cache/rofi3.druncache"          # rofi's app history: "count desktop-id" per line
STATE = f"{HOME}/.local/state/start-menu.json"
SPOTLIGHT = f"{HOME}/.config/rofi/scripts/spotlight.sh"

# Tabler (the desktop's interface icons); apps use their own (WhiteSur) icons
I = {k: chr(v) for k, v in dict(
    search=0xeb1c, chevron=0xea61, back=0xea19, project=0xf90f, file=0xeaa4, text=0xeaa2, pdf=0xfb10,
    photo=0xeb0a, movie=0xeafa, music=0xeafc, zip=0xed4e, sheet=0xf03e, code=0xebd0, folder=0xeaad,
    pin=0xec9c, unpin=0xed5f, window=0xefe6, hide=0xecf0, show=0xea9a, package=0xeaff, copy=0xea7a,
    terminal=0xebef, open=0xfaf7).items()}
FILE_ICONS = [(("png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "avif", "heic"), "photo"),
              (("mp4", "mkv", "webm", "mov", "avi"), "movie"), (("mp3", "flac", "wav", "ogg", "m4a", "opus"), "music"),
              (("pdf",), "pdf"), (("zip", "tar", "gz", "xz", "zst", "7z", "rar"), "zip"),
              (("xls", "xlsx", "ods", "csv"), "sheet"),
              (("py", "js", "ts", "lua", "sh", "fish", "rs", "go", "c", "h", "cpp", "json", "toml", "yaml", "yml",
                "css", "html", "conf", "ini", "rasi"), "code"),
              (("md", "txt", "doc", "docx", "odt", "rtf", "log"), "text")]

# categories, in tab order: the first whose freedesktop categories match wins
TABS = [("Development", {"Development", "IDE"}),
        ("Internet", {"Network", "WebBrowser", "Email", "Chat", "InstantMessaging"}),
        ("Media", {"AudioVideo", "Audio", "Video", "Graphics", "Player"}),
        ("Office", {"Office", "Education", "Science"}),
        ("Games", {"Game"}),
        ("System", {"System", "Settings", "Utility", "Monitor", "TerminalEmulator", "FileManager"})]

CSS = """
window.start, window.start.background { background: none; background-color: transparent; box-shadow: none; border: none; }
.search { padding: 12px; margin: 8px 6px 2px 6px; }
.search-icon { font-family: "tabler-icons"; font-size: 19.2px; color: @text2; }
.hint { font-family: "SF Pro Display"; font-size: 12pt; color: @text2; }
.typed { font-family: "SF Pro Display"; font-size: 12pt; font-weight: 700; color: @fg; }
.caption { color: @text2; font-size: 12px; font-weight: 500; }
button.link {
  min-height: 0; padding: 1px 6px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @text2; font-size: 12px; font-weight: 500;
}
button.link:hover { color: @fg; background: @hover; }
.glyph { font-family: "tabler-icons"; font-size: 14.4px; }
.tile { border-radius: var(--r-card); padding: 12px 0 9px 0; }
.tile-name { font-size: 12.5px; color: @fg; }
.row { border-radius: var(--r-card); padding: 9px 12px; }
.tile.hover, .row.hover { background: @hover; }
.tile.selected, .row.selected { background: @selected; }
.row-icon { font-family: "tabler-icons"; font-size: 17.4px; color: @fg; }
.row-name { font-size: 14.5px; }
.meta { color: @text3; font-size: 12px; font-feature-settings: "tnum"; }
.changed { color: @amber; font-size: 12px; }
.dot { min-width: 8px; min-height: 8px; border-radius: 99px; background: @amber; }
button.chip {
  min-height: 0; padding: 4px 12px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @text2; font-size: 12px;
}
button.chip:hover { color: @fg; }
button.chip.on { background: @selected; color: @fg; }
.empty { color: @text3; font-size: 12px; padding: 14px; }
.backdrop { background-color: rgba(0, 0, 0, 0.01); }
scrolledwindow, scrolledwindow > viewport { background: none; }
.preview-bg { background: linear-gradient(135deg, #4a4a42, #2b302f 55%, #3d4746); }
scrollbar slider { min-width: 4px; min-height: 24px; margin: 0; }
popover.menu > arrow { background: none; border: none; }
button.item {
  min-height: 0; padding: 6px 10px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @fg; font-size: 13px; font-weight: 400;
}
button.item:hover, button.item:focus-visible, button.item:focus { background: @hover; }
button.ws {
  min-height: 0; min-width: 0; padding: 3px 0; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: @fill; color: @fg; font-size: 11px;
}
button.ws:hover, button.ws:focus { background: @hover; color: @fg; }
.menu-caption { color: @text2; font-size: 11px; margin: 4px 10px 2px 10px; }
"""


# ── data ─────────────────────────────────────────────────────────────────────

def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def read_history():
    """{desktop id: launches}, shared with rofi's Apps tab."""
    hist = {}
    try:
        with open(HISTORY) as f:
            for line in f:
                n, _, app_id = line.strip().partition(" ")
                if n.isdigit() and app_id:
                    hist[app_id] = int(n)
    except OSError:
        pass
    return hist


def count_launch(app_id):
    hist = read_history()
    hist[app_id] = hist.get(app_id, 0) + 1
    try:
        tmp = HISTORY + ".start"
        with open(tmp, "w") as f:
            f.writelines(f"{n} {k}\n" for k, n in sorted(hist.items(), key=lambda kv: -kv[1]))
        os.replace(tmp, HISTORY)
    except OSError:
        pass


def new_packages():
    """Packages first installed (not upgraded) in the last NEW_DAYS days, from pacman's log."""
    since = time.time() - NEW_DAYS * 86400
    names = set()
    try:
        with open("/var/log/pacman.log", errors="replace") as f:
            for line in f:
                if "] installed " not in line:
                    continue
                m = re.match(r"\[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", line)
                if m and time.mktime(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")) >= since:
                    names.add(line.split("] installed ", 1)[1].split()[0])
    except OSError:
        pass
    return names


def owners(paths):
    """{.desktop path: pacman package} in one pacman call."""
    if not paths:
        return {}
    try:
        out = subprocess.run(["pacman", "-Qo", *paths], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    res = {}
    for line in out.splitlines():
        m = re.match(r"(.+) is owned by (\S+) ", line)
        if m:
            res[m.group(1)] = m.group(2)
    return res


def package_of(path):
    """(name, source) of the package that installed a .desktop file."""
    if "/flatpak/" in path:
        return os.path.basename(path).removesuffix(".desktop"), "Flatpak"
    if path.startswith(HOME):
        return path.replace(HOME, "~"), "your own file"
    name = owners([path]).get(path)
    if not name:
        return None
    foreign = subprocess.run(["pacman", "-Qqm", name], capture_output=True).returncode == 0
    return name, "AUR" if foreign else "Arch"


def tab_of(categories):
    cats = set(categories)
    for name, keys in TABS:
        if cats & keys:
            return name
    return "Other"


class App:
    def __init__(self, info):
        self.info = info
        self.id = info.get_id()
        self.name = info.get_display_name() or info.get_name() or self.id
        self.path = info.get_filename() or ""
        self.tab = tab_of([c for c in (info.get_categories() or "").split(";") if c])
        self.new = False


def load_apps():
    apps = {}
    for info in Gio.AppInfo.get_all():
        if not isinstance(info, GioUnix.DesktopAppInfo) or not info.should_show():
            continue
        a = App(info)
        apps.setdefault(a.id, a)
    return sorted(apps.values(), key=lambda a: a.name.lower())


def exec_argv(app, action=None):
    """The command of an app (or one of its desktop actions), field codes dropped."""
    kf = GLib.KeyFile()
    kf.load_from_file(app.path, GLib.KeyFileFlags.NONE)
    group = "Desktop Entry" if action is None else f"Desktop Action {action}"
    try:
        argv = GLib.shell_parse_argv(kf.get_string(group, "Exec"))[1]
    except GLib.Error:
        return None
    out = []
    for a in argv:
        if re.fullmatch(r"%[fFuUdDnNvmk]", a):
            continue
        if a == "%i":
            continue
        out.append(a.replace("%c", app.name).replace("%k", app.path).replace("%%", "%"))
    try:
        if kf.get_boolean("Desktop Entry", "Terminal"):
            out = ["kitty", "-e", *out]
    except GLib.Error:
        pass
    try:
        workdir = kf.get_string("Desktop Entry", "Path")
    except GLib.Error:
        workdir = ""
    return out, workdir


def hypr_exec(argv, workdir="", workspace=None):
    """Start it from Hyprland, like a keybind does: a clean environment, not a child of this
    service, and Hyprland's own rules (e.g. which workspace) apply."""
    cmd = shlex.join(argv)
    if workdir:
        cmd = f"cd {shlex.quote(workdir)} && {cmd}"
    rules = f', {{ workspace = "{workspace}" }}' if workspace else ""
    lua = f"hl.dsp.exec_cmd([==[{cmd}]==]{rules})"
    subprocess.Popen(["hyprctl", "dispatch", lua], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def recent_files(n):
    """[(path, modified epoch)] newest first, files that still exist."""
    out, seen = [], set()
    try:
        items = Gtk.RecentManager.get_default().get_items()
    except GLib.Error:
        return out
    rows = []
    for it in items:
        uri = it.get_uri()
        if not uri.startswith("file://"):
            continue
        path = unquote(urlparse(uri).path)
        if path in seen or "/.cache/" in path or "/tmp/" in path:
            continue
        seen.add(path)
        rows.append((path, it.get_modified().to_unix()))
    rows.sort(key=lambda r: -r[1])
    for path, t in rows:
        if os.path.isfile(path):                       # files: folders come and go in Dolphin all day
            out.append((path, t))
            if len(out) == n:
                break
    return out


def file_icon(path):
    if os.path.isdir(path):
        return I["folder"]
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    for exts, icon in FILE_ICONS:
        if ext in exts:
            return I[icon]
    return I["file"]


def copy(text, what):
    subprocess.run(["wl-copy"], input=text, text=True)
    subprocess.Popen(["notify-send", "-a", "Start", "-i", "edit-copy", "-t", "2500", "-h", "string:x-canonical-private-synchronous:copied", f"Copied {what}", text])


# ── widgets ──────────────────────────────────────────────────────────────────

def label(text="", css=None, xalign=0.0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in (css or "").split():
        lab.add_css_class(c)
    return lab


def link(text, glyph, cb, glyph_first=False):
    """A quiet text button with a Tabler glyph (in its own label: the text font has other glyphs there)."""
    b = pointer(Gtk.Button(can_focus=False))
    b.add_css_class("link")
    box = Gtk.Box(spacing=5)
    g = label(glyph, "glyph", valign=Gtk.Align.CENTER)
    parts = [g, label(text)] if glyph_first else [label(text), g]
    for w in parts:
        box.append(w)
    b.set_child(box)
    b.connect("clicked", lambda *_: cb())
    return b


def pointer(w):
    w.set_cursor(Gdk.Cursor.new_from_name("pointer"))
    return w


class Item(Gtk.Box):
    """Something you can select and open: an app tile, a project, a file."""

    def __init__(self, start, kind, **kw):
        super().__init__(**kw)
        self.start, self.kind = start, kind
        pointer(self)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self.add_css_class("hover"))
        motion.connect("leave", lambda *_: self.remove_css_class("hover"))
        self.add_controller(motion)
        click = Gtk.GestureClick(button=0)
        click.connect("released", self.on_click)
        self.add_controller(click)

    def on_click(self, g, _n, _x, _y):
        if g.get_current_button() == Gdk.BUTTON_SECONDARY:
            self.start.select_item(self)
            self.start.menu_for(self)
        elif g.get_current_button() == Gdk.BUTTON_PRIMARY:
            self.open()


class Tile(Item):
    def __init__(self, start, app):
        super().__init__(start, "app", orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.app = app
        self.add_css_class("tile")
        self.set_tooltip_text(app.name)
        over = Gtk.Overlay(halign=Gtk.Align.CENTER)
        img = Gtk.Image(pixel_size=52)
        img.set_from_gicon(app.info.get_icon() or Gio.ThemedIcon.new("application-x-executable"))
        over.set_child(img)
        if app.new:
            dot = Gtk.Box(halign=Gtk.Align.END, valign=Gtk.Align.START)
            dot.add_css_class("dot")
            dot.set_tooltip_text("Installed this week")
            over.add_overlay(dot)
        self.append(over)
        self.append(label(app.name, "tile-name", xalign=0.5, ellipsize=Pango.EllipsizeMode.END,
                          max_width_chars=12, width_chars=12))

    def open(self, workspace=None, action=None):
        cmd = exec_argv(self.app, action)
        if cmd:
            hypr_exec(cmd[0], cmd[1], workspace)
            count_launch(self.app.id)
        self.start.close()

    def alt(self):
        self.open()


class Row(Item):
    def __init__(self, start, kind, icon, name, meta, meta_css="meta", tip=None):
        super().__init__(start, kind, spacing=10)
        self.add_css_class("row")
        self.append(label(icon, "row-icon", valign=Gtk.Align.CENTER))
        self.append(label(name, "row-name", hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE))
        self.append(label(meta, meta_css, valign=Gtk.Align.CENTER))
        if tip:
            self.set_tooltip_text(tip)


class Project(Row):
    def __init__(self, start, repo):
        path, t, branch, changed = repo
        meta, css = (f"{changed} changed", "changed") if changed else (f"{branch} · {ago(t)}", "meta")
        super().__init__(start, "project", I["project"], os.path.basename(path), meta, css,
                         path.replace(HOME, "~"))
        self.path = path

    def open(self):
        hypr_exec([EDITOR, self.path])
        self.start.close()

    def alt(self):
        hypr_exec(["kitty", "--directory", self.path, "--title", os.path.basename(self.path)])
        self.start.close()

    def files(self):
        hypr_exec(["dolphin", self.path])
        self.start.close()


class File(Row):
    def __init__(self, start, path, t):
        super().__init__(start, "file", file_icon(path), os.path.basename(path), ago(t), tip=path.replace(HOME, "~"))
        self.path = path

    def open(self):
        hypr_exec(["xdg-open", self.path])
        self.start.close()

    def alt(self):
        hypr_exec(["dolphin", "--select", self.path])
        self.start.close()


# ── the card ─────────────────────────────────────────────────────────────────

class Start(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.Start",
                         flags=Gio.ApplicationFlags.NON_UNIQUE if PREVIEW else Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.apps, self.repos, self.files = [], [], []
        self.state = load_json(STATE, {"pinned": [], "hidden": []})
        self.items, self.sel = [], 0
        self.view, self.tab = "home", "All"
        self.menu = None
        self.last_input = 0
        self.handing_off = None                      # monotonic time Spotlight was asked to open
        self.new_pkgs, self.owner = set(), {}

    # ── setup
    def do_activate(self):
        self.hold()                                   # keep running while hidden
        # the shared look (~/.cache/theme/gtk4.css) with this widget's own CSS on top
        self.theme = Theme(CSS)
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("start")
        self.win = win
        if PREVIEW:
            return self.build_preview()
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "start")
        LayerShell.set_layer(win, LayerShell.Layer.OVERLAY)
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.EXCLUSIVE)
        LayerShell.set_anchor(win, LayerShell.Edge.TOP, True)
        LayerShell.set_margin(win, LayerShell.Edge.TOP, TOP)
        self.build_card()

        # an invisible, unblurred surface under the card catches clicks outside it (closes, like rofi)
        back = Gtk.Window(application=self)
        back.add_css_class("start")
        LayerShell.init_for_window(back)
        LayerShell.set_namespace(back, "start-backdrop")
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

        # rofi's own click-to-exit makes its surface fullscreen (no animation), so clicks outside a
        # rofi menu land on this instead while one is open: the same "click outside closes" as here
        self.rofi_catch = self.catcher("rofi-backdrop", lambda: subprocess.Popen(["pkill", "-x", "rofi"]))

        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
        GLib.timeout_add_seconds(5, self.idle_check)
        threading.Thread(target=self.watch_layers, daemon=True).start()
        self.reload_apps()
        self.refresh()

    def build_preview(self):
        self.win.set_default_size(WIDTH + 80, 640)
        self.win.set_decorated(False)
        self.backdrop = Gtk.Window()
        self.build_card(margin=40)
        self.win.get_child().add_css_class("preview-bg")
        self.reload_apps()
        self.refresh()
        self.win.present()
        self.show_all() if PREVIEW in ("all", "menu") else self.show_home()
        if PREVIEW == "menu":
            GLib.timeout_add(1500, lambda: self.menu_for(self.items[1]) and False)

    def build_card(self, margin=0):
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=WIDTH, margin_top=margin,
                            margin_start=margin, margin_end=margin, valign=Gtk.Align.START)
        self.card.add_css_class("card")
        if margin:
            outer = Gtk.Box()
            outer.append(self.card)
            self.win.set_child(outer)
        else:
            self.win.set_child(self.card)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=10, margin_end=10, margin_bottom=12)
        self.card.append(inner)
        # the "search box" is Spotlight's: typing hands over to it, this only says so
        search = Gtk.Box(spacing=10)
        search.add_css_class("search")
        search.append(label(I["search"], "search-icon", valign=Gtk.Align.CENTER))
        self.hint = label("Type to search apps, files, =12*7, > actions", "hint", hexpand=True)
        search.append(self.hint)
        inner.append(search)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150)
        inner.append(self.stack)
        self.stack.add_named(self.build_home(), "home")
        self.stack.add_named(self.build_all(), "all")

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.win.add_controller(keys)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda *_: self.touch())
        self.win.add_controller(motion)
        Gio.AppInfoMonitor.get().connect("changed", lambda *_: self.reload_apps())

    def catcher(self, namespace, on_click):
        """An invisible full-screen layer under a card that catches clicks outside it."""
        w = Gtk.Window(application=self)
        w.add_css_class("start")
        LayerShell.init_for_window(w)
        LayerShell.set_namespace(w, namespace)
        LayerShell.set_layer(w, LayerShell.Layer.TOP)
        LayerShell.set_keyboard_mode(w, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(w, -1)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(w, edge, True)
        box = Gtk.Box(hexpand=True, vexpand=True)
        box.add_css_class("backdrop")             # 1% tint: GTK doesn't draw a fully empty window
        w.set_child(box)
        click = Gtk.GestureClick(button=0)
        click.connect("released", lambda *_: (w.set_visible(False), on_click()))
        w.add_controller(click)
        return w

    def section(self, title, extra=None):
        head = Gtk.Box(margin_start=10, margin_end=6, margin_top=10, margin_bottom=4)
        head.append(label(title, "caption", hexpand=True, valign=Gtk.Align.CENTER))
        if extra:
            head.append(extra)
        return head

    def build_home(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        more = link("All apps", I["chevron"], self.show_all)
        page.append(self.section("Pinned", more))
        self.pinned = Gtk.Grid(column_homogeneous=True, row_spacing=2, column_spacing=2, margin_start=4, margin_end=4)
        page.append(self.pinned)
        cols = Gtk.Box(homogeneous=True, spacing=8, margin_top=4)
        left, right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL), Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.append(self.section("Projects", label("Super+O", "meta")))
        self.proj_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        left.append(self.proj_box)
        right.append(self.section("Recent files"))
        self.file_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        right.append(self.file_box)
        cols.append(left)
        cols.append(right)
        page.append(cols)
        return page

    def build_all(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        head = Gtk.Box(spacing=4, margin_start=4, margin_end=6, margin_top=6, margin_bottom=6)
        back = link("All apps", I["back"], self.show_home, glyph_first=True)
        head.append(back)
        self.chips = Gtk.Box(spacing=2, hexpand=True, halign=Gtk.Align.END)
        head.append(self.chips)
        page.append(head)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, min_content_height=120)
        self.all_grid = Gtk.Grid(column_homogeneous=True, row_spacing=2, column_spacing=2, margin_start=4, margin_end=10)
        self.scroll.set_child(self.all_grid)
        page.append(self.scroll)
        return page

    # ── data
    def reload_apps(self):
        apps = load_apps()
        for a in apps:
            a.new = self.owner.get(a.path) in self.new_pkgs
        self.apps = apps
        self.fill_home_apps()
        self.fill_all()

        def work(paths):                                # which apps are new: pacman, off the main thread
            new, own = new_packages(), owners([p for p in paths if p.startswith("/usr/")])
            GLib.idle_add(self.got_owners, new, own)
        threading.Thread(target=work, args=([a.path for a in apps],), daemon=True).start()

    def got_owners(self, new, own):
        changed = (new, own) != (self.new_pkgs, self.owner)
        self.new_pkgs, self.owner = new, own
        if changed:
            for a in self.apps:
                a.new = self.owner.get(a.path) in self.new_pkgs
            self.fill_home_apps()
            self.fill_all()
        return False

    def refresh(self):
        def work():
            repos, files = scan(limit=RECENT), recent_files(RECENT)
            GLib.idle_add(self.got_recent, repos, files)
        threading.Thread(target=work, daemon=True).start()

    def got_recent(self, repos, files):
        if (repos, files) != (self.repos, self.files):
            self.repos, self.files = repos, files
            self.fill_recent()
        return False

    def save_state(self):
        save_json(STATE, self.state)

    def pinned_apps(self):
        hist = read_history()
        by_id = {a.id: a for a in self.apps}
        hidden = set(self.state["hidden"])
        pins = [by_id[i] for i in self.state["pinned"] if i in by_id]
        pins.sort(key=lambda a: -hist.get(a.id, 0))
        rest = sorted((a for a in self.apps if a not in pins and a.id not in hidden and hist.get(a.id)),
                      key=lambda a: -hist[a.id])
        return (pins + rest)[:PINNED]

    # ── filling
    @staticmethod
    def clear(box):
        while (c := box.get_first_child()) is not None:
            box.remove(c)

    def fill_home_apps(self):
        self.clear(self.pinned)
        self.home_tiles = [Tile(self, a) for a in self.pinned_apps()]
        for i, t in enumerate(self.home_tiles):
            self.pinned.attach(t, i % COLS, i // COLS, 1, 1)
        for i in range(len(self.home_tiles), COLS):          # keep the columns when there are few
            self.pinned.attach(Gtk.Box(), i, 0, 1, 1)
        self.collect()

    def fill_recent(self):
        self.clear(self.proj_box)
        self.clear(self.file_box)
        self.proj_rows = [Project(self, r) for r in self.repos]
        self.file_rows = [File(self, p, t) for p, t in self.files]
        for r in self.proj_rows:
            self.proj_box.append(r)
        for r in self.file_rows:
            self.file_box.append(r)
        if not self.proj_rows:
            self.proj_box.append(label(f"No git repos in {ROOT.replace(HOME, '~')}", "empty"))
        if not self.file_rows:
            self.file_box.append(label("Nothing opened yet", "empty"))
        self.collect()

    def tabs(self):
        present = {a.tab for a in self.apps if a.id not in self.state["hidden"]}
        names = ["All"] + [n for n, _ in TABS if n in present] + (["Other"] if "Other" in present else [])
        return names + (["Hidden"] if self.state["hidden"] else [])

    def fill_all(self):
        tabs = self.tabs()
        if self.tab not in tabs:
            self.tab = "All"
        self.clear(self.chips)
        for name in tabs:
            b = pointer(Gtk.Button(label=name, can_focus=False))
            b.add_css_class("chip")
            if name == self.tab:
                b.add_css_class("on")
            b.connect("clicked", lambda _b, n=name: self.set_tab(n))
            self.chips.append(b)
        hidden = set(self.state["hidden"])
        if self.tab == "Hidden":
            apps = [a for a in self.apps if a.id in hidden]
        else:
            apps = [a for a in self.apps if a.id not in hidden and self.tab in ("All", a.tab)]
        self.clear(self.all_grid)
        self.all_tiles = [Tile(self, a) for a in apps]
        for i, t in enumerate(self.all_tiles):
            self.all_grid.attach(t, i % COLS, i // COLS, 1, 1)
        for i in range(len(self.all_tiles), COLS):
            self.all_grid.attach(Gtk.Box(), i, 0, 1, 1)
        self.scroll.get_vadjustment().set_value(0)
        self.collect()

    def set_tab(self, name):
        self.tab = name
        self.fill_all()
        self.select(0)

    def collect(self):
        """The selectable things of the current view, in reading order."""
        if self.view == "home":
            self.items = list(getattr(self, "home_tiles", [])) + list(getattr(self, "proj_rows", [])) + \
                list(getattr(self, "file_rows", []))
        else:
            self.items = list(getattr(self, "all_tiles", []))
        self.select(min(self.sel, len(self.items) - 1) if self.items else 0)

    # ── show / hide
    def toggle(self):
        self.close() if self.win.get_visible() else self.show()
        return True

    def show(self):
        self.theme.load()                             # a new wallpaper's colours
        self.handing_off = None
        self.hint.set_label("Type to search apps, files, =12*7, > actions")
        self.hint.set_css_classes(["hint"])
        self.fill_home_apps()                          # history may have moved (Spotlight launches count too)
        self.show_home()
        self.touch()
        self.backdrop.present()
        self.win.present()
        # if the card didn't come up, don't leave its invisible catcher over the screen (it eats clicks)
        GLib.timeout_add(1500, lambda: (self.win.get_mapped() or self.backdrop.set_visible(False), False)[1])
        self.refresh()

    def close(self):
        if self.menu:
            self.menu.popdown()
        self.win.set_visible(False)
        self.backdrop.set_visible(False)
        self.handing_off = None

    def show_home(self):
        self.view = "home"
        self.stack.set_visible_child_name("home")
        self.sel = 0
        self.collect()

    def show_all(self):
        self.view = "all"
        self.stack.set_visible_child_name("all")
        self.sel = 0
        self.collect()

    def touch(self):
        self.last_input = time.monotonic()

    def idle_check(self):
        if self.win.get_visible() and time.monotonic() - self.last_input > IDLE_CLOSE:
            self.close()
        if self.handing_off and time.monotonic() - self.handing_off > 2:
            self.close()                               # Spotlight never showed up
        return True

    # ── handing over to Spotlight
    def handoff(self, text):
        """Open Spotlight with what was typed; stay up (and keep the keyboard, so nothing types
        into the window below) until its card is on screen, then go."""
        if self.handing_off:
            return
        self.handing_off = time.monotonic()
        self.hint.set_label(text)
        self.hint.set_css_classes(["typed"])
        argv = [SPOTLIGHT, "-show", "actions"] if text == ">" else [SPOTLIGHT, "-filter", text]
        hypr_exec(argv)

    def watch_layers(self):
        """Hyprland's event socket: when rofi's layer opens, hand the screen over to it."""
        path = f"{os.environ.get('XDG_RUNTIME_DIR')}/hypr/{os.environ.get('HYPRLAND_INSTANCE_SIGNATURE')}/.socket2.sock"
        while True:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(path)
                buf = b""
                while True:
                    data = s.recv(4096)
                    if not data:
                        break
                    buf += data
                    *lines, buf = buf.split(b"\n")
                    for ln in lines:
                        if ln == b"openlayer>>rofi":
                            if self.handing_off:
                                GLib.idle_add(self.close)
                            GLib.idle_add(self.rofi_catch.present)
                        elif ln == b"closelayer>>rofi":
                            GLib.idle_add(self.rofi_catch.set_visible, False)
            except OSError:
                pass
            time.sleep(2)

    # ── selection
    def select_item(self, item):
        if item in self.items:
            self.select(self.items.index(item))

    def select(self, i):
        for it in self.items:
            it.remove_css_class("selected")
        if not self.items:
            self.sel = 0
            return
        self.sel = max(0, min(i, len(self.items) - 1))
        it = self.items[self.sel]
        it.add_css_class("selected")
        if self.view == "all":
            adj = self.scroll.get_vadjustment()
            ok, b = it.compute_bounds(self.all_grid)
            if ok:
                top, bottom = b.get_y(), b.get_y() + b.get_height()
                if top < adj.get_value():
                    adj.set_value(top)
                elif bottom > adj.get_value() + adj.get_page_size():
                    adj.set_value(bottom - adj.get_page_size())

    def move(self, dx, dy):
        """Arrow keys: the nearest item in that direction (same row / column first)."""
        if not self.items:
            return
        ok, b = self.items[self.sel].compute_bounds(self.card)
        if not ok:
            return
        cx, cy = b.get_x() + b.get_width() / 2, b.get_y() + b.get_height() / 2
        best, best_d = None, None
        for i, it in enumerate(self.items):
            ok, c = it.compute_bounds(self.card)
            if not ok or i == self.sel:
                continue
            vx, vy = c.get_x() + c.get_width() / 2 - cx, c.get_y() + c.get_height() / 2 - cy
            along, across = (vx * dx, abs(vy)) if dx else (vy * dy, abs(vx))
            if along <= 4:
                continue
            d = along + across * 3
            if best_d is None or d < best_d:
                best, best_d = i, d
        if best is not None:
            self.select(best)

    # ── context menu
    def menu_for(self, item):
        if self.menu:
            self.menu.popdown()
        pop = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.BOTTOM)
        pop.add_css_class("menu")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, width_request=250)
        pop.set_child(box)

        def entry(icon, text, cb, meta=None):
            b = pointer(Gtk.Button())
            b.add_css_class("item")
            row = Gtk.Box(spacing=10)
            row.append(label(icon, "row-icon"))
            row.append(label(text, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            if meta:
                row.append(label(meta, "meta"))
            b.set_child(row)
            b.connect("clicked", lambda *_: (pop.popdown(), cb()))
            box.append(b)
            return b

        if item.kind == "app":
            app = item.app
            if app.id in self.state["pinned"]:
                entry(I["unpin"], "Unpin from Start", lambda: self.set_pin(app, False))
            else:
                entry(I["pin"], "Pin to Start", lambda: self.set_pin(app, True))
            for act in app.info.list_actions():
                entry(I["window"], app.info.get_action_name(act), lambda a=act: item.open(action=a))
            box.append(label("Open on workspace", "menu-caption"))
            ws = Gtk.Box(homogeneous=True, spacing=3, margin_start=8, margin_end=8, margin_bottom=4)
            for n in range(1, 10):
                b = pointer(Gtk.Button(label=str(n)))
                b.add_css_class("ws")
                b.connect("clicked", lambda _b, n=n: (pop.popdown(), item.open(workspace=str(n))))
                ws.append(b)
            box.append(ws)
            if app.id in self.state["hidden"]:
                entry(I["show"], "Show in Start", lambda: self.set_hidden(app, False))
            else:
                entry(I["hide"], "Hide from Start", lambda: self.set_hidden(app, True))
            pkg = entry(I["package"], "Finding its package…", lambda: None)
            pkg.set_sensitive(False)

            def find():
                res = package_of(app.path)
                GLib.idle_add(show_pkg, res)

            def show_pkg(res):
                if res:
                    name, src = res
                    row = pkg.get_child()
                    row.get_first_child().get_next_sibling().set_label(name)
                    row.append(label(src, "meta"))
                    pkg.set_tooltip_text("Copy the package name")
                    pkg.connect("clicked", lambda *_: (pop.popdown(), copy(name, "package name")))
                    pkg.set_sensitive(True)
                else:
                    pkg.set_visible(False)
                return False
            threading.Thread(target=find, daemon=True).start()
        elif item.kind == "project":
            entry(I["code"], "Open in Windsurf", item.open, "Enter")
            entry(I["terminal"], "Terminal here", item.alt, "Ctrl+Enter")
            entry(I["folder"], "Show in Files", item.files)
            entry(I["copy"], "Copy path", lambda: (copy(item.path, "path"), self.close()))
        else:
            entry(I["open"], "Open", item.open, "Enter")
            entry(I["folder"], "Show in folder", item.alt, "Ctrl+Enter")
            entry(I["copy"], "Copy path", lambda: (copy(item.path, "path"), self.close()))

        pop.set_parent(item)
        pop.connect("closed", lambda p: GLib.idle_add(self.drop_menu, p))
        self.menu = pop
        pop.popup()
        first = box.get_first_child()
        if first:
            first.grab_focus()

    def drop_menu(self, pop):
        if self.menu is pop:
            self.menu = None
        pop.unparent()
        return False

    def set_pin(self, app, on):
        pins = [i for i in self.state["pinned"] if i != app.id]
        if on:
            pins.append(app.id)
        self.state["pinned"] = pins
        self.save_state()
        self.fill_home_apps()

    def set_hidden(self, app, on):
        hidden = [i for i in self.state["hidden"] if i != app.id]
        if on:
            hidden.append(app.id)
            self.state["pinned"] = [i for i in self.state["pinned"] if i != app.id]
        self.state["hidden"] = hidden
        self.save_state()
        self.fill_home_apps()
        self.fill_all()

    # ── keys
    def on_key(self, _c, keyval, _code, state):
        self.touch()
        if self.menu is not None:                      # the menu handles its own keys (Esc closes it)
            return False
        if self.handing_off:
            return True                                # Spotlight is on its way: swallow, don't leak
        name = Gdk.keyval_name(keyval) or ""
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & (Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK))
        cur = self.items[self.sel] if self.items else None
        if name == "Escape":
            self.show_home() if self.view == "all" else self.close()
        elif name in ("Left", "Right") and shift and self.view == "all":
            tabs = self.tabs()
            i = tabs.index(self.tab) if self.tab in tabs else 0
            self.set_tab(tabs[(i + (1 if name == "Right" else -1)) % len(tabs)])
        elif name in ("Left", "Right", "Up", "Down"):
            self.move(*{"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}[name])
        elif name == "Tab":
            self.select((self.sel + 1) % max(1, len(self.items)))
        elif name == "ISO_Left_Tab":
            self.select((self.sel - 1) % max(1, len(self.items)))
        elif name in ("Return", "KP_Enter"):
            if cur:
                cur.alt() if ctrl else cur.open()
        elif name == "Menu" or (shift and name == "F10"):
            if cur:
                self.menu_for(cur)
        elif name in ("Page_Down", "Page_Up", "Home", "End") and self.view == "all":
            step = {"Page_Down": COLS * 3, "Page_Up": -COLS * 3, "Home": -10**6, "End": 10**6}[name]
            self.select(self.sel + step)
        elif ctrl or alt:
            return False
        elif self.view == "home" and len(name) == 1 and name in "123456789" and int(name) <= len(self.home_tiles):
            self.home_tiles[int(name) - 1].open()
        else:
            ch = chr(Gdk.keyval_to_unicode(keyval) or 0)
            if ch.isprintable() and not ch.isspace() and ch != "\0":
                self.handoff(ch)
            else:
                return False
        return True


if __name__ == "__main__":
    Start().run(None)
