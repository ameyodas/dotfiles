#!/usr/bin/env python3
"""Keyboard shortcuts window (Super+/, or rofi: see ~/.config/rofi/scripts/keybinds.sh).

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
Looks: pywal colours (~/.cache/wal/colors-waybar.css), SF Pro, same frame as the other windows.
"""
import copy
import ctypes
import importlib.util
import json
import os
import subprocess
import sys

# GTK 4.24 + Hyprland: don't let GTK's empty background-effect disable window blur
os.environ.setdefault("GDK_WAYLAND_DISABLE", "ext_background_effect_manager_v1")

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk, Pango  # noqa: E402

_spec = importlib.util.spec_from_file_location("binds", os.path.expanduser("~/.config/rofi/scripts/binds.py"))
binds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(binds)

APP_ID = "dev.ameyo.Keybinds"
WAL_CSS = os.path.expanduser("~/.cache/wal/colors-waybar.css")
U = 56      # one key unit, px
GAP = 5     # space between keys, px
MOD_ORDER = ["SUPER", "CTRL", "ALT", "SHIFT"]
MOD_LABEL = {"SUPER": "Super", "CTRL": "Ctrl", "ALT": "Alt", "SHIFT": "Shift"}
DISPATCHERS = [
    "window.close", "window.kill", "window.fullscreen", "window.float", "window.pseudo", "window.pin",
    "window.center", "window.move", "window.resize", "window.drag", "window.swap", "window.cycle_next",
    "window.bring_to_top", "window.tag", "window.signal", "focus", "workspace.toggle_special",
    "workspace.move", "workspace.rename", "workspace.swap_monitors", "group.toggle", "group.next",
    "group.prev", "group.lock", "group.move_window", "layout", "cursor.move_to_corner", "dpms",
    "send_shortcut", "pass", "global", "submap", "reload_config", "force_renderer_reload", "exit",
]
ISO_LAYOUTS = {"gb", "uk", "ie", "de", "at", "ch", "fr", "be", "es", "it", "pt", "se", "no", "dk", "fi",
               "is", "nl", "hu", "cz", "sk", "si", "hr", "rs", "ro", "gr", "tr", "ee", "lv", "lt", "latam"}

# --- the board: (evdev keycode or None for a gap, width in units) ---------------------------------
F_ROW = [(1, 1), (None, 1), (59, 1), (60, 1), (61, 1), (62, 1), (None, .5), (63, 1), (64, 1), (65, 1),
         (66, 1), (None, .5), (67, 1), (68, 1), (87, 1), (88, 1)]
NAV = [[(99, 1), (70, 1), (119, 1)],          # PrtSc ScrLk Pause (beside the F row)
       [(110, 1), (102, 1), (104, 1)],        # Ins Home PgUp
       [(111, 1), (107, 1), (109, 1)],        # Del End PgDn
       [],
       [(None, 1), (103, 1)],                 # Up
       [(105, 1), (108, 1), (106, 1)]]        # Left Down Right
BOTTOM = [(29, 1.25), (125, 1.25), (56, 1.25), (57, 6.25), (100, 1.25), (126, 1.25), (127, 1.25), (97, 1.25)]


def board(shape):
    """[(row, keycode, x units, width units, height units)] for the main block (ANSI or ISO)."""
    r1 = [(41, 1)] + [(c, 1) for c in range(2, 14)] + [(14, 2)]
    if shape == "iso":
        r2 = [(15, 1.5)] + [(c, 1) for c in range(16, 28)]
        r3 = [(58, 1.75)] + [(c, 1) for c in range(30, 41)] + [(43, 1)]
        r4 = [(42, 1.25), (86, 1)] + [(c, 1) for c in range(44, 54)] + [(54, 2.75)]
    else:
        r2 = [(15, 1.5)] + [(c, 1) for c in range(16, 28)] + [(43, 1.5)]
        r3 = [(58, 1.75)] + [(c, 1) for c in range(30, 41)] + [(28, 2.25)]
        r4 = [(42, 2.25)] + [(c, 1) for c in range(44, 54)] + [(54, 2.75)]
    out = []
    for row, keys in enumerate([F_ROW, r1, r2, r3, r4, BOTTOM]):
        x = 0.0
        for kc, w in keys:
            if kc is not None:
                out.append((row, kc, x, w, 1))
            x += w
    if shape == "iso":                         # the tall Enter: right edge of rows 2-3
        out.append((2, 28, 15 - 1.25, 1.25, 2))
    for row, keys in enumerate(NAV):
        x = 15.4
        for kc, w in keys:
            if kc is not None:
                out.append((row, kc, x, w, 1))
            x += w
    return out


# --- xkbcommon: what each key types on the active layout --------------------------------------------
class _Names(ctypes.Structure):
    _fields_ = [(n, ctypes.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]


SYM_LABEL = {
    "Return": "Enter", "BackSpace": "Backspace", "Tab": "Tab", "Caps_Lock": "Caps", "Shift_L": "Shift",
    "Shift_R": "Shift", "Control_L": "Ctrl", "Control_R": "Ctrl", "Super_L": "Super", "Super_R": "Super",
    "Meta_L": "Super", "Alt_L": "Alt", "Alt_R": "Alt", "ISO_Level3_Shift": "AltGr", "Menu": "Menu",
    "space": "", "Escape": "Esc", "Delete": "Del", "Insert": "Ins", "Home": "Home", "End": "End",
    "Prior": "PgUp", "Next": "PgDn", "Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "Print": "PrtSc",
    "Scroll_Lock": "ScrLk", "Pause": "Pause", "Multi_key": "Compose",
}
MOD_SYMS = {"Super_L": "SUPER", "Super_R": "SUPER", "Meta_L": "SUPER", "Control_L": "CTRL",
            "Control_R": "CTRL", "Alt_L": "ALT", "Alt_R": "ALT", "Shift_L": "SHIFT", "Shift_R": "SHIFT"}


class Layout:
    """Key names and legends for the main keyboard's active layout (from Hyprland)."""

    def __init__(self):
        self.name, rules, model, layout, variant, options = "English (US)", "", "", "us", "", ""
        try:
            kbs = json.loads(subprocess.run(["hyprctl", "devices", "-j"], capture_output=True, text=True,
                                            timeout=2).stdout)["keyboards"]
            kb = next((k for k in kbs if k.get("main")), kbs[0])
            i = kb.get("active_layout_index", 0) or 0
            layouts, variants = kb.get("layout", "us").split(","), kb.get("variant", "").split(",")
            layout = layouts[min(i, len(layouts) - 1)] or "us"
            variant = variants[i] if i < len(variants) else ""
            rules, model, options = kb.get("rules", ""), kb.get("model", ""), kb.get("options", "")
            self.name = kb.get("active_keymap") or layout
        except Exception:
            pass
        self.layout = layout
        self.base = {}      # xkb keycode -> keysym name, unshifted ("e", "Return", "slash", ...)
        self.shifted = {}   # xkb keycode -> shifted character, when it isn't just the capital
        self.char = {}      # xkb keycode -> unshifted character
        lib = ctypes.CDLL("libxkbcommon.so.0")
        lib.xkb_context_new.restype = ctypes.c_void_p
        lib.xkb_context_new.argtypes = [ctypes.c_int]
        lib.xkb_keymap_new_from_names.restype = ctypes.c_void_p
        lib.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Names), ctypes.c_int]
        lib.xkb_keymap_key_get_syms_by_level.restype = ctypes.c_int
        lib.xkb_keymap_key_get_syms_by_level.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                                         ctypes.c_uint32,
                                                         ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32))]
        lib.xkb_keysym_get_name.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        lib.xkb_keysym_to_utf32.restype = ctypes.c_uint32
        lib.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint32]
        ctx = lib.xkb_context_new(0)
        enc = lambda s: (s or "").encode() or None  # noqa: E731
        names = _Names(enc(rules), enc(model), enc(layout), enc(variant), enc(options))
        keymap = lib.xkb_keymap_new_from_names(ctx, ctypes.byref(names), 0)
        if not keymap:
            names = _Names(None, None, b"us", None, None)
            keymap = lib.xkb_keymap_new_from_names(ctx, ctypes.byref(names), 0)
        buf = ctypes.create_string_buffer(64)

        def sym(kc, level):
            arr = ctypes.POINTER(ctypes.c_uint32)()
            n = lib.xkb_keymap_key_get_syms_by_level(keymap, kc, 0, level, ctypes.byref(arr))
            return arr[0] if n > 0 else 0

        for kc in range(9, 256):
            s = sym(kc, 0)
            if not s:
                continue
            lib.xkb_keysym_get_name(s, buf, 64)
            self.base[kc] = buf.value.decode()
            ch = chr(lib.xkb_keysym_to_utf32(s) or 0)
            if ch.isprintable() and ch.strip():
                self.char[kc] = ch
                s2 = sym(kc, 1)
                ch2 = chr(lib.xkb_keysym_to_utf32(s2) or 0) if s2 else ""
                if ch2.strip() and ch2.isprintable() and ch2 != ch.upper():
                    self.shifted[kc] = ch2
        # keysym name (lower case) -> keycode, first one wins
        self.by_name = {}
        for kc in sorted(self.base):
            self.by_name.setdefault(self.base[kc].lower(), kc)

    def legend(self, kc):
        name = self.base.get(kc - 0, "")
        if kc in self.char:
            return self.char[kc].upper()
        if name in SYM_LABEL:
            return SYM_LABEL[name]
        if name.startswith("F") and name[1:].isdigit():
            return name
        return name.replace("_", " ")

    def shape(self):
        s = os.environ.get("KEYBINDS_SHAPE", "").lower()
        if s in ("ansi", "iso"):
            return s
        return "iso" if self.layout in ISO_LAYOUTS else "ansi"


# --- the binds -------------------------------------------------------------------------------------
class Item:
    def __init__(self, keys, desc, group, source, index=None, entry=None, enabled=True):
        self.keys = keys
        mods, key = binds.parse(keys)
        self.mods = frozenset(mods)
        self.key = key
        self.canon = binds.canonical(keys)
        self.desc = desc or ""
        self.group = group or ""
        self.source = source          # "file" (keybinds.json) or "code" (binds.lua)
        self.index = index            # position in keybinds.json
        self.entry = entry
        self.enabled = enabled
        self.place = None             # keycode on the board, or "name:<key>" for the extra row

    def text(self):
        e = self.entry or {}
        return " ".join([self.keys, self.desc, self.group, str(e.get("exec", "")), str(e.get("dsp", ""))]).lower()


def model():
    """[Item]: everything in keybinds.json (turned-off ones too) plus the live binds that are code."""
    items, error = [], None
    try:
        data = binds.load()
    except Exception as e:  # noqa: BLE001
        data, error = {"binds": []}, f"keybinds.json can't be read: {e}"
    from_file = set()
    for i, b in enumerate(data.get("binds", [])):
        it = Item(b.get("keys", ""), b.get("desc", ""), b.get("group", ""), "file", i, b, b.get("enabled", True))
        items.append(it)
        if it.enabled:
            from_file.add(it.canon)
    try:
        seen = set()
        for r in binds.live():
            if r["release"] or r["canon"] in from_file or r["canon"] in seen:
                continue
            seen.add(r["canon"])
            items.append(Item(r["keys"], r["desc"], "", "code"))
    except Exception as e:  # noqa: BLE001
        error = error or f"Hyprland isn't answering: {e}"
    return items, error


def hypr(*args):
    try:
        return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def mods_text(mods):
    return " + ".join(MOD_LABEL[m] for m in MOD_ORDER if m in mods)


CSS = """
window.kb {
  background: alpha(@background, 0.30);   /* see-through + Hyprland blur, like rofi */
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
window.kb.shot > overlay { background: @background; }
.head { margin: 18px 24px 6px 24px; }
.title { font-size: 18px; font-weight: 700; }
.sub { color: alpha(@foreground, 0.50); font-size: 12px; }
entry.search > image { margin: 0 8px 0 4px; }
entry.search {
  min-height: 32px; min-width: 260px;
  border-radius: 12px;
  background: alpha(@foreground, 0.07);
  border: none; outline: none; box-shadow: none;
  color: @foreground;
}
.chips button, button.chip {
  min-height: 24px;
  padding: 2px 12px 0 12px;
  border-radius: 999px;
  border: none; box-shadow: none;
  background: alpha(@foreground, 0.05);
  color: alpha(@foreground, 0.70);
  font-size: 12px; font-weight: 600;
}
.chips button:hover, button.chip:hover { background: alpha(@foreground, 0.10); }
.chips button:checked, button.chip:checked { background: alpha(@foreground, 0.85); color: @background; }
.chips .lbl { color: alpha(@foreground, 0.45); font-size: 12px; margin-right: 4px; }

/* the keys */
button.key {
  padding: 4px 6px;
  border-radius: 9px;
  border: 1px solid alpha(@foreground, 0.06);
  box-shadow: none;
  background: alpha(@foreground, 0.035);
  color: alpha(@foreground, 0.55);
  min-height: 0; min-width: 0;
}
button.key:hover { background: alpha(@foreground, 0.08); }
button.key .cap { font-size: 11px; font-weight: 600; }
button.key .shift { font-size: 9px; color: alpha(@foreground, 0.35); }
button.key .desc { font-size: 9px; color: @foreground; }
button.key .dot { min-width: 5px; min-height: 5px; border-radius: 999px; background: alpha(@foreground, 0.35); }
button.key.bound { background: alpha(@foreground, 0.15); color: @foreground; border-color: alpha(@foreground, 0.10); }
button.key.bound:hover { background: alpha(@foreground, 0.21); }
button.key.off .desc { color: alpha(@foreground, 0.40); text-decoration: line-through; }
button.key.modon { background: alpha(@foreground, 0.80); color: @background; }
button.key.modon .shift { color: alpha(@background, 0.5); }
button.key.dim { opacity: 0.30; }
button.key.match { border-color: alpha(@foreground, 0.75); }
button.key.selected { border: 1.5px solid @foreground; }
button.key.flash { background: alpha(@foreground, 0.45); }
.extra { margin-top: 6px; }
.extra flowboxchild { min-height: 0; }
selection, entry selection, text selection { background: alpha(@foreground, 0.25); color: @foreground; }
.extra .lbl { color: alpha(@foreground, 0.45); font-size: 11px; margin-right: 4px; }
button.key.pill { padding: 3px 9px 2px 9px; border-radius: 999px; }
button.key.pill .cap { font-size: 11px; font-weight: 500; }

/* the panel under the board */
.panel {
  margin: 10px 24px 16px 24px;
  background: alpha(@foreground, 0.04);
  border-radius: 14px;
  padding: 12px 14px;
}
.panel .ptitle { font-size: 14px; font-weight: 700; }
.panel .hint { color: alpha(@foreground, 0.45); font-size: 12px; }
.panel list, .panel scrolledwindow, .panel viewport { background: transparent; }
.panel row { padding: 4px 6px; border-radius: 10px; background: transparent; }
.panel row:hover { background: alpha(@foreground, 0.05); }
.combo {
  font-family: "JetBrainsMono Nerd Font Propo", monospace; font-size: 11px;
  background: alpha(@foreground, 0.09); border-radius: 7px; padding: 2px 8px;
}
.group { color: alpha(@foreground, 0.45); font-size: 11px; }
.code { color: alpha(@foreground, 0.45); font-size: 11px; font-style: italic; }
.rowoff .rdesc { color: alpha(@foreground, 0.40); text-decoration: line-through; }
button.pill {
  min-height: 28px; padding: 0 14px;
  border-radius: 999px; border: none; box-shadow: none;
  background: alpha(@foreground, 0.08);
  color: @foreground; font-weight: 600;
}
button.pill:hover { background: alpha(@foreground, 0.14); }
button.primary { background: @foreground; color: @background; }
button.primary:hover { background: alpha(@foreground, 0.85); }
button.danger:hover { background: alpha(#ed5f6e, 0.28); }
button.icon {
  min-width: 28px; min-height: 28px; padding: 0;
  border-radius: 999px; border: none; box-shadow: none;
  background: transparent; color: alpha(@foreground, 0.70);
  font-family: "Material Symbols Rounded"; font-size: 17px;
}
button.icon:hover { background: alpha(@foreground, 0.12); color: @foreground; }
button.icon.danger:hover { background: alpha(#ed5f6e, 0.28); }
.panel entry {
  min-height: 30px; border-radius: 9px;
  background: alpha(@foreground, 0.07); border: none; box-shadow: none; color: @foreground;
}
.panel .flbl { color: alpha(@foreground, 0.55); font-size: 12px; }
.panel dropdown > button { min-height: 28px; border-radius: 9px; background: alpha(@foreground, 0.07); border: none; box-shadow: none; }
.panel checkbutton { font-size: 12px; }
.warn { color: #f0aa50; font-size: 12px; }
.err { color: #ed5f6e; font-size: 12px; }
button.rec { font-family: "JetBrainsMono Nerd Font Propo", monospace; min-width: 220px; }
button.rec.on { background: alpha(#ed5f6e, 0.30); }
.toast {
  margin-bottom: 22px; padding: 6px 8px 6px 16px;
  border-radius: 999px;
  background: alpha(@background, 0.95);
  border: 1px solid alpha(#ffffff, 0.12);
}
switch { min-height: 18px; background: alpha(@foreground, 0.12); border: none; box-shadow: none; }
switch:checked { background: alpha(@foreground, 0.75); }
switch > slider { background: @foreground; border: none; box-shadow: none; }
switch:checked > slider { background: @background; }
flowboxchild { padding: 0; background: transparent; }
"""


def label(text="", cls=None, xalign=0.0, **kw):
    lbl = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in ([cls] if isinstance(cls, str) else cls or []):
        lbl.add_css_class(c)
    return lbl


def button(text, cls=(), cb=None, tip=None):
    b = Gtk.Button(label=text)
    for c in cls:
        b.add_css_class(c)
    if cb:
        b.connect("clicked", lambda *_: cb())
    if tip:
        b.set_tooltip_text(tip)
    return b


class KeyButton(Gtk.Button):
    def __init__(self, place, width, height, cap, shifted=""):
        super().__init__()
        self.place = place
        self.add_css_class("key")
        self.set_focusable(False)
        self.set_size_request(width, height)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        top = self.top = Gtk.Box(spacing=4)
        self.cap = label(cap, "cap")
        top.append(self.cap)
        if shifted:
            top.append(label(shifted, "shift"))
        top.append(Gtk.Box(hexpand=True))
        self.dot = Gtk.Box(valign=Gtk.Align.CENTER)
        self.dot.add_css_class("dot")
        top.append(self.dot)
        box.append(top)
        self.desc = label("", "desc", wrap=True, lines=3 if height > U else 2, ellipsize=Pango.EllipsizeMode.END,
                          wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=1, hexpand=True, valign=Gtk.Align.START)
        box.append(self.desc)
        self.set_child(box)

    def show_state(self, desc, classes, dot):
        for c in ("bound", "off", "modon", "dim", "match", "selected"):
            self.remove_css_class(c)
        for c in classes:
            self.add_css_class(c)
        self.desc.set_text(desc)
        self.desc.set_visible(bool(desc))
        self.dot.set_visible(dot)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, shot=None):
        super().__init__(application=app, title="Keyboard shortcuts")
        self.add_css_class("kb")
        if shot:
            self.add_css_class("shot")
        self.set_decorated(False)
        self.set_default_size(1180, 800)
        self.layout = Layout()
        self.chips_mods = {"SUPER"}       # layer picked with the chips
        self.held = set()                 # modifiers held on the real keyboard
        self.selected = None              # place of the selected key
        self.query = ""
        self.editing = None               # Item being edited, or "new"
        self.recording = False
        self.undo_data = None
        self.items, self.error = [], None
        self.keys = {}                    # place -> KeyButton

        overlay = Gtk.Overlay()
        self.set_child(overlay)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.root = root
        overlay.set_child(root)

        # header: title, search, layer chips
        head = Gtk.Box(spacing=12)
        head.add_css_class("head")
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        tbox.append(label("Keyboard shortcuts", "title"))
        self.sub = label("", "sub")
        tbox.append(self.sub)
        head.append(tbox)
        head.append(Gtk.Box(hexpand=True))
        self.search = Gtk.SearchEntry(placeholder_text="Search shortcuts  (Ctrl+F)")
        self.search.add_css_class("search")
        self.search.connect("search-changed", lambda e: self.set_query(e.get_text()))
        self.search.connect("stop-search", lambda e: (e.set_text(""), self.set_focus(None)))
        head.append(self.search)
        head.append(button("add", ("icon",), lambda: self.edit("new"), "New shortcut"))
        head.append(button("close", ("icon",), self.close, "Close (Esc)"))
        root.append(head)

        chips = Gtk.Box(spacing=6, margin_start=24, margin_end=24, margin_bottom=10)
        chips.add_css_class("chips")
        chips.append(label("Layer", "lbl"))
        self.chip = {}
        for m in MOD_ORDER:
            b = Gtk.ToggleButton(label=MOD_LABEL[m], active=m in self.chips_mods)
            b.set_focusable(False)
            b.connect("toggled", self.on_chip, m)
            self.chip[m] = b
            chips.append(b)
        self.layer_hint = label("", "lbl", margin_start=8)
        chips.append(self.layer_hint)
        root.append(chips)

        # the board
        self.fixed = Gtk.Fixed(halign=Gtk.Align.CENTER)
        root.append(self.fixed)
        self.extra = Adw.WrapBox(child_spacing=5, line_spacing=5, justify=Adw.JustifyMode.NONE)
        self.extra.add_css_class("extra")
        width = int(18.4 * U) - GAP              # as wide as the board
        root.append(Adw.Clamp(child=self.extra, maximum_size=width, tightening_threshold=width))
        self.build_board()

        # panel: details of the selected key / search results, or the editor
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.stack.add_css_class("panel")
        self.detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.stack.add_named(self.detail, "detail")
        self.editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.stack.add_named(Gtk.ScrolledWindow(child=self.editor, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                propagate_natural_height=False), "edit")
        root.append(self.stack)

        # toast with Undo
        self.toast = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP,
                                  halign=Gtk.Align.CENTER, valign=Gtk.Align.END)
        tb = Gtk.Box(spacing=10)
        tb.add_css_class("toast")
        self.toast_lbl = label("")
        tb.append(self.toast_lbl)
        self.undo_btn = button("Undo", ("pill",), self.undo)
        tb.append(self.undo_btn)
        self.toast.set_child(tb)
        overlay.add_overlay(self.toast)
        self.toast_id = 0

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key)
        keys.connect("modifiers", self.on_modifiers)
        self.add_controller(keys)
        grab = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        grab.connect("key-pressed", self.on_grab_key)
        grab.connect("modifiers", self.on_grab_mods)
        self.add_controller(grab)
        self.connect("close-request", self.on_close)

        self.reload()

    # --- data ---------------------------------------------------------------------------------------
    def reload(self):
        self.items, self.error = model()
        for it in self.items:
            k = it.key.lower()
            if k.startswith("code:") and k[5:].isdigit():
                kc = int(k[5:])
            else:
                kc = self.layout.by_name.get(k)
            it.place = kc if kc in self.keys and not k.startswith("mouse") else "name:" + k
        self.build_extra()
        n = sum(1 for i in self.items if i.enabled)
        self.sub.set_text(f"{n} shortcuts · {self.layout.name} · {self.layout.shape().upper()}")
        self.render()

    def set_query(self, text):
        self.query = text
        self.render()

    def layer(self):
        return frozenset(self.held) if self.held else frozenset(self.chips_mods)

    def on_place(self, place):
        return [i for i in self.items if i.place == place]

    # --- board ----------------------------------------------------------------------------------------
    def build_board(self):
        for row, kc, x, w, h in board(self.layout.shape()):
            xkc = kc + 8
            px_y = row * U + (int(U * 0.2) if row > 0 else 0)
            b = KeyButton(xkc, int(w * U) - GAP, int(h * U) - GAP, self.layout.legend(xkc),
                          self.layout.shifted.get(xkc, ""))
            b.connect("clicked", self.on_key_click)
            self.fixed.put(b, int(x * U), px_y)
            self.keys[xkc] = b

    def build_extra(self):
        """Mouse buttons and bound keys that aren't drawn on the board."""
        for place in [p for p in self.keys if isinstance(p, str)]:
            del self.keys[place]
        while (c := self.extra.get_first_child()):
            self.extra.remove(c)
        names = ["mouse:272", "mouse:273", "mouse:274", "mouse_up", "mouse_down", "mouse:278", "mouse:277"]
        for it in self.items:
            if isinstance(it.place, str) and it.place[5:] not in names:
                names.append(it.place[5:])
        for n in names:
            place = "name:" + n
            cap = binds.NAMES.get(n, {"mouse:274": "Middle click"}.get(n, n))
            if cap.endswith(" key"):
                cap = cap[:-4]
            b = KeyButton(place, -1, -1, cap)
            b.base_cap = cap
            b.add_css_class("pill")
            b.set_hexpand(False)                 # the dot's spacer would stretch it
            b.get_child().set_valign(Gtk.Align.CENTER)
            b.desc.set_visible(False)
            b.connect("clicked", self.on_key_click)
            self.extra.append(b)
            self.keys[place] = b

    def render(self):
        layer = self.layer()
        q = self.query.lower().strip()
        for place, b in self.keys.items():
            its = self.on_place(place)
            here = [i for i in its if i.mods == layer]
            classes, desc = [], ""
            if q:
                hits = [i for i in its if q in i.text()]
                if hits:
                    h = next((i for i in hits if i.mods == layer), hits[0])
                    classes.append("match")
                    classes.append("bound" if h.enabled else "off")
                    desc = h.desc if h.mods in (layer, frozenset()) else f"{mods_text(h.mods)}: {h.desc}"
                else:
                    classes.append("dim")
            elif here:
                h = next((i for i in here if i.enabled), here[0])
                classes.append("bound" if h.enabled else "off")
                desc = h.desc
            sym = self.layout.base.get(place) if isinstance(place, int) else None
            if sym in MOD_SYMS and MOD_SYMS[sym] in layer:
                classes.append("modon")
            if place == self.selected:
                classes.append("selected")
            dot = bool(not q and any(i.mods != layer for i in its))
            if isinstance(place, str):
                b.cap.set_text(b.base_cap + (f"  ·  {desc}" if desc else ""))
                b.show_state("", classes, dot)
                b.set_tooltip_text("\n".join(f"{binds.key_label(i.keys)}: {i.desc}" for i in its) or None)
            else:
                b.show_state(desc, classes, dot)
        text = mods_text(layer) or "No modifier"
        self.layer_hint.set_text(f"showing {text} + key" + ("  (held)" if self.held else "")
                                 + "  ·  hold modifiers or press a key to look it up")
        if self.stack.get_visible_child_name() != "edit":
            self.show_detail()

    # --- detail panel ----------------------------------------------------------------------------------
    def clear(self, box):
        while (c := box.get_first_child()):
            box.remove(c)

    def item_row(self, it, show_key=True):
        row = Gtk.Box(spacing=10)
        if not it.enabled:
            row.add_css_class("rowoff")
        combo = label(binds.key_label(it.keys), "combo")
        combo.set_size_request(170, -1)
        row.append(combo)
        row.append(label(it.desc or "—", "rdesc", hexpand=True, ellipsize=Pango.EllipsizeMode.END))
        if it.group:
            row.append(label(it.group, "group"))
        if it.source == "code":
            row.append(label("in binds.lua (code)", "code"))
        else:
            sw = Gtk.Switch(active=it.enabled, valign=Gtk.Align.CENTER, tooltip_text="On / off")
            sw.connect("notify::active", lambda s, _p, it=it: self.set_enabled(it, s.get_active()))
            row.append(sw)
            row.append(button("edit", ("icon",), lambda it=it: self.edit(it), "Edit"))
            row.append(button("delete", ("icon", "danger"), lambda it=it: self.delete(it), "Delete"))
        lr = Gtk.ListBoxRow(child=row, activatable=True)
        lr.item = it
        return lr

    def show_detail(self):
        self.clear(self.detail)
        if self.error:
            self.detail.append(label(self.error, "err"))
        q = self.query.lower().strip()
        top = Gtk.Box(spacing=10)
        self.detail.append(top)
        lst = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        lst.connect("row-activated", lambda _l, r: self.jump(r.item))
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=lst)
        if q:
            hits = [i for i in self.items if q in i.text()]
            top.append(label(f"{len(hits)} match" + ("" if len(hits) == 1 else "es"), "ptitle", hexpand=True))
            for it in hits:
                lst.append(self.item_row(it))
            self.detail.append(sc)
            return
        if self.selected is None:
            top.append(label("Press or click a key", "ptitle", hexpand=True))
            top.append(button("New shortcut", ("pill",), lambda: self.edit("new")))
            self.detail.append(label(
                "Keys with a description do something on the layer shown above; a dot means the key has "
                "shortcuts on other layers. Pick a layer with the chips or by holding Super, Ctrl, Alt or "
                "Shift. Shortcuts saved here go to ~/.config/hypr/keybinds.json and apply at once.",
                "hint", wrap=True))
            return
        b = self.keys.get(self.selected)
        name = b.cap.get_text() if b else str(self.selected)
        key = self.key_name(self.selected)
        name = name or "Space"
        top.append(label(name if name.lower() == key.lower() else f"{name}  ·  {key}", "ptitle", hexpand=True))
        layer = self.layer()
        its = sorted(self.on_place(self.selected),
                     key=lambda i: (i.mods != layer, [m not in i.mods for m in MOD_ORDER]))
        free = not any(i.mods == layer and i.enabled for i in its)
        if free:
            combo = binds.join(layer, key)
            top.append(button(f"Add {binds.key_label(combo)}", ("pill",),
                              lambda: self.edit("new", combo)))
        else:
            top.append(button("Add on another layer", ("pill",), lambda: self.edit("new", binds.join(set(), key))))
        if not its:
            self.detail.append(label("Nothing is bound to this key yet.", "hint"))
            return
        for it in its:
            lst.append(self.item_row(it))
        self.detail.append(sc)

    def key_name(self, place):
        """The key's name as Hyprland reads it ('E', 'slash', 'mouse:272', ...)."""
        if isinstance(place, str):
            return place[5:]
        n = self.layout.base.get(place, f"code:{place}")
        return n.upper() if len(n) == 1 else n

    def jump(self, it):
        if it.place is None:
            return
        self.selected = it.place
        self.chips_mods = set(it.mods)
        for m, b in self.chip.items():
            b.handler_block_by_func(self.on_chip)
            b.set_active(m in it.mods)
            b.handler_unblock_by_func(self.on_chip)
        self.render()

    # --- events --------------------------------------------------------------------------------------
    def on_chip(self, btn, m):
        (self.chips_mods.add if btn.get_active() else self.chips_mods.discard)(m)
        self.render()

    def on_key_click(self, b):
        sym = self.layout.base.get(b.place) if isinstance(b.place, int) else None
        if sym in MOD_SYMS:                    # clicking a modifier key flips that layer chip
            m = MOD_SYMS[sym]
            self.chip[m].set_active(m not in self.chips_mods)
            return
        if self.stack.get_visible_child_name() == "edit" and not self.recording:
            self.cancel_edit()
        self.selected = b.place
        self.render()

    def on_modifiers(self, _c, state):
        held = set()
        if state & Gdk.ModifierType.SUPER_MASK:
            held.add("SUPER")
        if state & Gdk.ModifierType.CONTROL_MASK:
            held.add("CTRL")
        if state & Gdk.ModifierType.ALT_MASK:
            held.add("ALT")
        if state & Gdk.ModifierType.SHIFT_MASK:
            held.add("SHIFT")
        if held != self.held:
            self.held = held
            self.render()
        return False

    def on_key(self, _c, keyval, keycode, state):
        if keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() == "edit":
                self.cancel_edit()
            elif self.query:
                self.search.set_text("")
            elif self.selected is not None:
                self.selected = None
                self.render()
            else:
                self.close()
            return True
        if keyval in (Gdk.KEY_f, Gdk.KEY_F) and state & Gdk.ModifierType.CONTROL_MASK:
            self.search.grab_focus()
            return True
        if self.stack.get_visible_child_name() == "edit":
            return False
        if keycode in self.keys and self.layout.base.get(keycode) not in MOD_SYMS:
            self.selected = keycode
            b = self.keys[keycode]
            b.add_css_class("flash")
            GLib.timeout_add(160, lambda: b.remove_css_class("flash") or False)
            self.render()
            return True
        return False

    # --- recording a shortcut ------------------------------------------------------------------------
    def on_grab_mods(self, c, state):
        if self.recording:
            self.on_modifiers(c, state)
            held = self.layer() if self.held else set()
            self.rec_btn.set_label((mods_text(held) + " + …") if held else "Press the shortcut…")
        return False

    def on_grab_key(self, _c, keyval, keycode, state):
        if not self.recording:
            return False
        name = self.layout.base.get(keycode)
        if name in MOD_SYMS or name in ("Caps_Lock", "ISO_Level3_Shift", None):
            return True
        mods = set()
        for m, mask in (("SUPER", Gdk.ModifierType.SUPER_MASK), ("CTRL", Gdk.ModifierType.CONTROL_MASK),
                        ("ALT", Gdk.ModifierType.ALT_MASK), ("SHIFT", Gdk.ModifierType.SHIFT_MASK)):
            if state & mask:
                mods.add(m)
        self.stop_recording()
        self.set_combo(binds.join(mods, name.upper() if len(name) == 1 else name))
        return True

    def start_recording(self):
        if self.recording:
            self.stop_recording()
            return
        self.recording = True
        hypr("dispatch", 'hl.dsp.submap("keycapture")')
        self.rec_btn.add_css_class("on")
        self.rec_btn.set_label("Press the shortcut…")
        self.set_focus(None)
        self.rec_started = GLib.get_monotonic_time()
        GLib.timeout_add(250, self.watch_submap)

    def watch_submap(self):
        """Esc (Hyprland's, in the submap) or 15 s without a key ends recording."""
        if not self.recording:
            return False
        if hypr("submap") != "keycapture" or GLib.get_monotonic_time() - self.rec_started > 15_000_000:
            self.stop_recording()
            self.update_combo_label()
            return False
        return True

    def stop_recording(self):
        if not self.recording:
            return
        self.recording = False
        hypr("dispatch", 'hl.dsp.submap("reset")')
        self.rec_btn.remove_css_class("on")
        self.held = set()

    # --- editor --------------------------------------------------------------------------------------
    def edit(self, it, combo=None):
        self.editing = it
        e = copy.deepcopy(it.entry) if it != "new" else {
            "keys": combo or "", "desc": "", "group": self.guess_group(), "exec": ""}
        self.clear(self.editor)
        new = it == "new"

        top = Gtk.Box(spacing=8)
        top.append(label("New shortcut" if new else "Edit shortcut", "ptitle", hexpand=True))
        self.err = label("", "err")
        top.append(self.err)
        if not new:
            top.append(button("Delete", ("pill", "danger"), lambda: self.delete(it)))
        top.append(button("Cancel", ("pill",), self.cancel_edit))
        self.save_btn = button("Save", ("pill", "primary"), self.save_edit)
        top.append(self.save_btn)
        self.editor.append(top)

        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        self.editor.append(grid)
        r = 0

        # keys: record or set by hand
        grid.attach(label("Shortcut", "flbl"), 0, r, 1, 1)
        kb = Gtk.Box(spacing=6)
        self.rec_btn = button("", ("pill", "rec"), self.start_recording, "Record: press the combination (Esc cancels)")
        kb.append(self.rec_btn)
        self.mod_checks = {}
        for m in MOD_ORDER:
            c = Gtk.ToggleButton(label=MOD_LABEL[m])
            c.add_css_class("chip")
            c.connect("toggled", lambda *_: self.combo_changed())
            self.mod_checks[m] = c
            kb.append(c)
        self.key_entry = Gtk.Entry(placeholder_text="key: E, slash, Print, mouse:272…", hexpand=True)
        self.key_entry.connect("changed", lambda *_: self.combo_changed())
        kb.append(self.key_entry)
        grid.attach(kb, 1, r, 1, 1)
        r += 1
        self.conflict = label("", "warn", wrap=True)
        grid.attach(self.conflict, 1, r, 1, 1)
        r += 1

        grid.attach(label("Description", "flbl"), 0, r, 1, 1)
        self.desc_entry = Gtk.Entry(text=e.get("desc", ""), hexpand=True, placeholder_text="What it does")
        grid.attach(self.desc_entry, 1, r, 1, 1)
        r += 1

        grid.attach(label("Group", "flbl"), 0, r, 1, 1)
        gb = Gtk.Box(spacing=6)
        self.group_entry = Gtk.Entry(text=e.get("group", ""), width_chars=14)
        gb.append(self.group_entry)
        for g in self.groups():
            gb.append(button(g, ("chip",), lambda g=g: self.group_entry.set_text(g)))
        grid.attach(gb, 1, r, 1, 1)
        r += 1

        grid.attach(label("Does", "flbl"), 0, r, 1, 1)
        ab = Gtk.Box(spacing=6)
        self.kind_cmd = Gtk.ToggleButton(label="Run a command")
        self.kind_dsp = Gtk.ToggleButton(label="Hyprland action")
        self.kind_dsp.set_group(self.kind_cmd)
        for b in (self.kind_cmd, self.kind_dsp):
            b.add_css_class("chip")
            b.connect("toggled", lambda *_: self.kind_changed())
            ab.append(b)
        grid.attach(ab, 1, r, 1, 1)
        r += 1

        self.cmd_entry = Gtk.Entry(text=e.get("exec", ""), hexpand=True,
                                   placeholder_text="command, e.g. kitty  or  ~/.config/hypr/scripts/ocr.sh")
        self.dsp_box = Gtk.Box(spacing=6)
        dsps = list(DISPATCHERS)
        if e.get("dsp") and e["dsp"] not in dsps:
            dsps.append(e["dsp"])
        self.dsp_names = dsps
        self.dsp_drop = Gtk.DropDown.new_from_strings(dsps)
        self.dsp_drop.set_enable_search(True)
        if e.get("dsp"):
            self.dsp_drop.set_selected(dsps.index(e["dsp"]))
        self.dsp_box.append(self.dsp_drop)
        self.arg_entry = Gtk.Entry(hexpand=True, placeholder_text='argument as JSON, e.g. {"workspace": 3}  (optional)',
                                   text=json.dumps(e["arg"], ensure_ascii=False) if "arg" in e else "")
        self.dsp_box.append(self.arg_entry)
        stackd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        stackd.append(self.cmd_entry)
        stackd.append(self.dsp_box)
        grid.attach(stackd, 1, r, 1, 1)
        r += 1

        grid.attach(label("Options", "flbl"), 0, r, 1, 1)
        ob = Gtk.Box(spacing=14)
        opts = e.get("opts", {})
        self.opt = {}
        for k, t in (("repeating", "Repeat while held"), ("locked", "Works on the lock screen"),
                     ("release", "Fire on release")):
            c = Gtk.CheckButton(label=t, active=bool(opts.get(k)))
            self.opt[k] = c
            ob.append(c)
        grid.attach(ob, 1, r, 1, 1)
        self.extra_opts = {k: v for k, v in opts.items() if k not in self.opt and k != "mouse"}

        (self.kind_dsp if e.get("dsp") else self.kind_cmd).set_active(True)
        self.kind_changed()
        self.set_combo(e.get("keys", ""))
        self.stack.set_visible_child_name("edit")
        GLib.idle_add(lambda: self.desc_entry.grab_focus() and False)

    def groups(self):
        out = []
        for i in self.items:
            if i.group and i.group not in out:
                out.append(i.group)
        return out

    def guess_group(self):
        if self.selected is not None:
            for i in self.on_place(self.selected):
                if i.group:
                    return i.group
        return ""

    def kind_changed(self):
        dsp = self.kind_dsp.get_active()
        self.cmd_entry.set_visible(not dsp)
        self.dsp_box.set_visible(dsp)

    def set_combo(self, keys):
        mods, key = binds.parse(keys)
        self._setting = True
        for m, c in self.mod_checks.items():
            c.set_active(m in mods)
        self.key_entry.set_text(key)
        self._setting = False
        self.combo_changed()

    def current_combo(self):
        mods = {m for m, c in self.mod_checks.items() if c.get_active()}
        key = self.key_entry.get_text().strip()
        return binds.join(mods, key) if key else ""

    def update_combo_label(self):
        combo = self.current_combo()
        self.rec_btn.set_label(("⏺  " + binds.key_label(combo)) if combo else "⏺  Record shortcut")

    def combo_changed(self):
        if getattr(self, "_setting", False):
            return
        self.update_combo_label()
        combo = self.current_combo()
        canon = binds.canonical(combo) if combo else ""
        clash = [i for i in self.items if canon and i.canon == canon and i.enabled and i is not self.editing]
        self.clash = clash
        if clash:
            c = clash[0]
            if c.source == "code":
                self.conflict.set_text(f"Already used by “{c.desc}” (a code bind in binds.lua). Pick another.")
            else:
                self.conflict.set_text(f"Already used by “{c.desc}”. Saving turns that one off.")
        else:
            self.conflict.set_text("")
        self.conflict.set_visible(bool(clash))

    def cancel_edit(self):
        self.stop_recording()
        self.editing = None
        self.stack.set_visible_child_name("detail")
        self.render()

    def save_edit(self):
        combo = self.current_combo()
        if not combo:
            return self.err.set_text("Set a key first.")
        if any(c.source == "code" for c in self.clash):
            return self.err.set_text("That shortcut is taken by a code bind.")
        e = {"keys": combo, "desc": self.desc_entry.get_text().strip(),
             "group": self.group_entry.get_text().strip() or "Other"}
        if self.kind_dsp.get_active():
            e["dsp"] = self.dsp_names[self.dsp_drop.get_selected()]
            arg = self.arg_entry.get_text().strip()
            if arg:
                try:
                    e["arg"] = json.loads(arg)
                except ValueError:
                    try:
                        e["arg"] = json.loads(json.dumps(arg))   # a bare word: use it as a string
                    except ValueError:
                        return self.err.set_text("The argument isn't valid JSON.")
        else:
            cmd = self.cmd_entry.get_text().strip()
            if not cmd:
                return self.err.set_text("Type a command.")
            e["exec"] = cmd
        opts = dict(self.extra_opts)
        for k, c in self.opt.items():
            if c.get_active():
                opts[k] = True
        if combo.lower().split(" + ")[-1].startswith("mouse:"):
            opts["mouse"] = True
        if opts:
            e["opts"] = opts
        if not e["desc"]:
            e["desc"] = e.get("exec", e.get("dsp", "")).split("/")[-1]
        editing, clash = self.editing, [c for c in self.clash if c.source == "file"]

        def change(data):
            lst = data["binds"]
            for c in clash:
                lst[c.index]["enabled"] = False
            if editing == "new":
                # after the last bind of its group, so the file stays grouped
                at = max((n for n, b in enumerate(lst) if b.get("group") == e["group"]), default=len(lst) - 1)
                lst.insert(at + 1, e)
            else:
                if lst[editing.index].get("enabled") is False:
                    e["enabled"] = False
                lst[editing.index] = e
        self.stop_recording()
        if self.commit(change, f"Saved {binds.key_label(combo)}"):
            self.editing = None
            self.stack.set_visible_child_name("detail")
            mods, key = binds.parse(combo)
            self.jump_to_combo(combo)

    def jump_to_combo(self, combo):
        canon = binds.canonical(combo)
        for i in self.items:
            if i.canon == canon:
                self.jump(i)
                return
        self.render()

    def set_enabled(self, it, on):
        if it.enabled == on:
            return

        def change(data):
            b = data["binds"][it.index]
            if on:
                b.pop("enabled", None)
                for o in data["binds"]:   # turning one on turns off whatever had its keys
                    if o is not b and o.get("enabled", True) and binds.canonical(o.get("keys", "")) == it.canon:
                        o["enabled"] = False
            else:
                b["enabled"] = False
        if on and any(i.canon == it.canon and i.source == "code" for i in self.items):
            self.show_toast("A code bind in binds.lua has these keys", undo=False)
            self.render()
            return
        self.commit(change, f"{binds.key_label(it.keys)} turned {'on' if on else 'off'}")

    def delete(self, it):
        def change(data):
            del data["binds"][it.index]
        if self.commit(change, f"Deleted {binds.key_label(it.keys)}"):
            self.editing = None
            self.stack.set_visible_child_name("detail")
            self.render()

    # --- saving ----------------------------------------------------------------------------------
    def commit(self, change, msg):
        try:
            data = binds.load()
            before = copy.deepcopy(data)
            change(data)
            binds.save(data)
        except Exception as ex:  # noqa: BLE001
            self.show_toast(f"Couldn't save: {ex}", undo=False)
            return False
        self.undo_data = before
        self.apply(msg, undo=True)
        return True

    def apply(self, msg, undo):
        hypr("reload")
        errs = hypr("configerrors")
        GLib.timeout_add(250, lambda: self.reload() or False)
        if errs and errs.strip() and errs.strip() != "ok":
            self.show_toast("Saved, but Hyprland reports: " + errs.strip().splitlines()[0][:90], undo=undo)
        else:
            self.show_toast(msg, undo=undo)

    def undo(self):
        if self.undo_data is None:
            return
        try:
            binds.save(self.undo_data)
        except Exception as ex:  # noqa: BLE001
            return self.show_toast(f"Couldn't undo: {ex}", undo=False)
        self.undo_data = None
        self.apply("Undone", undo=False)

    def show_toast(self, msg, undo):
        self.toast_lbl.set_text(msg)
        self.undo_btn.set_visible(undo and self.undo_data is not None)
        self.toast.set_reveal_child(True)
        self.toast_id += 1
        n = self.toast_id
        GLib.timeout_add(6000, lambda: (n == self.toast_id and self.toast.set_reveal_child(False)) and False)

    def on_close(self, *_):
        self.stop_recording()      # never leave Hyprland in the capture submap
        return False

    # --- screenshot (for checking the look without showing the window) --------------------------------
    def shot(self, path):
        w, h = self.root.get_width(), self.root.get_height()
        snap = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(self.get_child()).snapshot(snap, w, h)
        node = snap.to_node()
        if node:
            self.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w, h)).save_to_png(path)
        self.get_application().quit()
        return False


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
        prov = Gtk.CssProvider()
        try:
            css = open(WAL_CSS).read()
        except OSError:
            css = "@define-color background #101014;\n@define-color foreground #e6e6e6;\n"
        prov.load_from_string(css + CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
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
        self.win.present()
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
