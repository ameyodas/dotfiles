"""What the window knows without drawing anything: the board, the active layout's legends
(xkbcommon), and the binds. Nothing in here imports GTK."""
import ctypes
import json
import os
import subprocess

import hypr_binds as binds   # the binds, shared with the command palette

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
