"""The picker window: the card with its search box, tabs, category chips and grid, filling and
selecting, using a character (paste or copy), the right-click menu, and show / hide."""
import json
import os
import signal
import subprocess
import threading
import time
import unicodedata

from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk, Pango
from gi.repository import Gtk4LayerShell as LayerShell

from theme_css import Theme, key_hints

from char_data import (Ch, PREVIEW, TONES, load_emoji, load_kaomoji, load_symbols, load_unicode,
                       load_state, save_state, match, rank)
from char_style import CSS, TONE_COLOURS, I_SEARCH, label, pointer

WIDTH = 680                   # the same width as Spotlight's search
TOP = 200
GRID_H = 330                  # the grid scrolls inside this
IDLE_CLOSE = 60
RECENTS = 30
RESULTS = 400                 # most search results shown
COLS = {"Emoji": 10, "Kaomoji": 3, "Symbols": 12, "Unicode": 2}
TABS = list(COLS)
PASTE = [os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk"), "paste"]   # desk/actions/paste.sh
PLACEHOLDERS = {"Emoji": "Search emoji: fire, heart, thumbs up", "Kaomoji": "Search kaomoji: shrug, table, love, cat",
                "Symbols": "Search symbols: arrow, check, euro, alpha", "Unicode": "Search any character by name"}


def paste(value, window):
    """Into the app you were in, pasted (desk/actions/paste.sh: Chromium apps drop typed emoji);
    the clipboard gets back what it had."""
    subprocess.run([*PASTE, "text", *window], input=value.encode())


def active_window():
    """(address, class) of the focused window."""
    try:
        w = json.loads(subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True,
                                      text=True, timeout=1).stdout or "{}")
        return (w["address"], w.get("class", "")) if w.get("address") else ()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ()



# ── the picker ───────────────────────────────────────────────────────────────

class Picker(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.CharPicker",
                         flags=Gio.ApplicationFlags.NON_UNIQUE if PREVIEW else Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.state = load_state()
        self.data = {"Emoji": load_emoji(), "Kaomoji": load_kaomoji(), "Symbols": load_symbols(), "Unicode": []}
        self.tab = self.state["tab"] if self.state["tab"] in TABS else "Emoji"
        self.cat = None
        self.cells, self.shown, self.sel = [], [], 0
        self.menu = None
        self.last_input = 0
        self.prev_win = ()

    def do_activate(self):
        self.hold()
        # the shared look (~/.cache/theme/gtk4.css) with this widget's own CSS on top
        self.theme = Theme(CSS)
        self.win = Gtk.ApplicationWindow(application=self)
        self.win.add_css_class("chars")
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=WIDTH, valign=Gtk.Align.START)
        self.card.add_css_class("card")
        if PREVIEW:
            self.win.set_default_size(WIDTH + 80, 620)
            self.win.set_decorated(False)
            outer = Gtk.Box()
            outer.add_css_class("preview-bg")
            self.card.set_margin_top(40)
            self.card.set_margin_start(40)
            outer.append(self.card)
            self.win.set_child(outer)
            self.backdrop = Gtk.Window()
        else:
            LayerShell.init_for_window(self.win)
            LayerShell.set_namespace(self.win, "chars")
            LayerShell.set_layer(self.win, LayerShell.Layer.OVERLAY)
            LayerShell.set_keyboard_mode(self.win, LayerShell.KeyboardMode.EXCLUSIVE)
            LayerShell.set_anchor(self.win, LayerShell.Edge.TOP, True)
            LayerShell.set_margin(self.win, LayerShell.Edge.TOP, TOP)
            self.win.set_child(self.card)
            self.backdrop = self.make_backdrop()
        self.build()

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.win.add_controller(keys)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda *_: self.touch())
        self.win.add_controller(motion)
        if not PREVIEW:
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
            GLib.timeout_add_seconds(5, self.idle_check)
        threading.Thread(target=self.index_unicode, daemon=True).start()
        if PREVIEW:
            self.show()

    def make_backdrop(self):
        """An invisible, unblurred surface under the card: a click outside closes, like rofi."""
        back = Gtk.Window(application=self)
        back.add_css_class("chars")
        LayerShell.init_for_window(back)
        LayerShell.set_namespace(back, "chars-backdrop")
        LayerShell.set_layer(back, LayerShell.Layer.TOP)
        LayerShell.set_keyboard_mode(back, LayerShell.KeyboardMode.NONE)
        LayerShell.set_exclusive_zone(back, -1)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(back, edge, True)
        catcher = Gtk.Box(hexpand=True, vexpand=True)
        catcher.add_css_class("backdrop")
        back.set_child(catcher)
        outside = Gtk.GestureClick()
        outside.connect("released", lambda *_: self.close())
        back.add_controller(outside)
        return back

    def index_unicode(self):
        chars = load_unicode()
        GLib.idle_add(self.got_unicode, chars)

    def got_unicode(self, chars):
        self.data["Unicode"] = chars
        if self.tab == "Unicode":
            self.fill()
        return False

    # ── layout
    def build(self):
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=10, margin_end=10, margin_bottom=10)
        self.card.append(inner)
        search = Gtk.Box(spacing=10)
        search.add_css_class("search")
        search.append(label(I_SEARCH, "search-icon", valign=Gtk.Align.CENTER))
        self.entry = Gtk.Entry(hexpand=True)
        self.entry.add_css_class("search-entry")
        self.entry.connect("changed", lambda *_: self.fill())
        search.append(self.entry)
        inner.append(search)

        bar = Gtk.Box(spacing=4, margin_start=4, margin_end=8, margin_top=2)
        self.tab_buttons = {}
        for t in TABS:
            b = pointer(Gtk.Button(label=t, can_focus=False))
            b.add_css_class("tab")
            b.connect("clicked", lambda _b, t=t: self.set_tab(t))
            self.tab_buttons[t] = b
            bar.append(b)
        bar.append(Gtk.Box(hexpand=True))
        self.tones = Gtk.Box(spacing=5, valign=Gtk.Align.CENTER)
        self.tone_buttons = []
        for i in range(len(TONE_COLOURS)):
            b = pointer(Gtk.Button(can_focus=False, tooltip_text=(TONES[i] or "default").capitalize() + " skin tone"))
            b.add_css_class("tone")
            b.add_css_class(f"tone{i}")
            b.connect("clicked", lambda _b, i=i: self.set_tone(i))
            self.tone_buttons.append(b)
            self.tones.append(b)
        bar.append(self.tones)
        inner.append(bar)

        self.chips = Gtk.Box(spacing=2, margin_start=4, margin_top=6, margin_bottom=4, height_request=26)
        inner.append(self.chips)

        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         min_content_height=GRID_H, max_content_height=GRID_H)
        self.grid = Gtk.Grid(column_homogeneous=True, row_spacing=2, column_spacing=2, margin_end=10)
        click = Gtk.GestureClick(button=0)
        click.connect("released", self.on_grid_click)
        self.grid.add_controller(click)
        self.scroll.set_child(self.grid)
        inner.append(self.scroll)

        line = Gtk.Box(margin_top=6, margin_bottom=6)
        line.add_css_class("hairline")
        inner.append(line)
        foot = Gtk.Box(spacing=10, margin_start=8, margin_end=8)
        self.peek = label("", "peek", xalign=0.5)
        self.peek_name = label("", "peek-name", hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        foot.append(self.peek)
        foot.append(self.peek_name)
        foot.append(label(key_hints("Enter", "put in", "Shift+Enter", "copy", "right-click", "more", "Esc", "close"), "keys"))
        inner.append(foot)

    # ── filling
    def categories(self):
        items = self.data[self.tab]
        cats = []
        if self.state["recent"].get(self.tab):
            cats.append("Recent")
        for ch in items:
            if ch.group not in cats and self.tab != "Unicode":
                cats.append(ch.group)
        return cats

    def recent_items(self):
        by_value = {ch.value: ch for ch in self.data[self.tab]}
        out = []
        for v in self.state["recent"].get(self.tab, []):
            ch = by_value.get(v)
            if ch is None and self.tab == "Unicode" and v:
                ch = Ch(v, unicodedata.name(v[0], "").lower(), "Unicode")
            if ch:
                out.append(ch)
        return out

    def fill(self, keep_scroll=False):
        q = self.entry.get_text().strip().lower()
        cats = self.categories()
        if self.cat not in cats:
            self.cat = cats[0] if cats else None
        self.entry.set_placeholder_text(PLACEHOLDERS[self.tab])
        for t, b in self.tab_buttons.items():
            (b.add_css_class if t == self.tab else b.remove_css_class)("on")
        self.tones.set_visible(self.tab == "Emoji")
        for i, b in enumerate(self.tone_buttons):
            (b.add_css_class if i == self.state["tone"] else b.remove_css_class)("on")

        while (c := self.chips.get_first_child()) is not None:
            self.chips.remove(c)
        for cat in cats:
            b = pointer(Gtk.Button(label=cat, can_focus=False))
            b.add_css_class("chip")
            if cat == self.cat and not q:
                b.add_css_class("on")
            b.connect("clicked", lambda _b, c=cat: self.set_cat(c))
            self.chips.append(b)

        if q:
            recent = {ch.value: i for i, ch in enumerate(self.recent_items())}
            hits = [(rank(ch, q, recent, self.tab != "Kaomoji"), i, ch) for i, ch in enumerate(self.data[self.tab]) if match(ch, q)]
            hits.sort(key=lambda h: (h[0], h[1]))
            shown = [ch for _, _, ch in hits[:RESULTS]]
        elif self.tab == "Unicode" and self.cat != "Recent":
            shown = []
        elif self.cat == "Recent":
            shown = self.recent_items()
        else:
            shown = [ch for ch in self.data[self.tab] if ch.group == self.cat]
        self.shown = shown
        self.draw(q)
        self.select(0)
        if not keep_scroll:
            self.scroll.get_vadjustment().set_value(0)

    def shown_value(self, ch):
        """What gets typed: emoji in the chosen skin tone when they have one."""
        if ch.tones and self.state["tone"] and ch.tones[self.state["tone"]]:
            return ch.tones[self.state["tone"]]
        return ch.value

    def draw(self, q):
        while (c := self.grid.get_first_child()) is not None:
            self.grid.remove(c)
        cols = COLS[self.tab]
        self.cells = []
        for i, ch in enumerate(self.shown):
            cell = Gtk.Box(spacing=8)
            cell.add_css_class("cell")
            cell.ch = ch
            if self.tab == "Unicode":
                cell.append(label(ch.value, "uni-char", xalign=0.5))
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
                col.append(label(ch.name.capitalize(), "uni-name", ellipsize=Pango.EllipsizeMode.END))
                col.append(label(f"U+{ord(ch.value[0]):04X}", "uni-code"))
                cell.append(col)
            else:
                css = {"Emoji": "emo", "Kaomoji": "kao", "Symbols": "sym"}[self.tab]
                cell.append(label(self.shown_value(ch), css, xalign=0.5, hexpand=True,
                                  ellipsize=Pango.EllipsizeMode.END))
            cell.set_tooltip_text(ch.name.capitalize())
            pointer(cell)
            self.grid.attach(cell, i % cols, i // cols, 1, 1)
            self.cells.append(cell)
        for i in range(len(self.cells), cols):          # keep the columns' width with few results
            self.grid.attach(Gtk.Box(), i, 0, 1, 1)
        if not self.cells:
            if self.tab == "Unicode" and not q:
                text = "Type a name: degree, section, arrow right, check, ohm, infinity"
            elif self.tab == "Unicode" and not self.data["Unicode"]:
                text = "Reading the Unicode names…"
            else:
                text = "Nothing matches"
            self.grid.attach(label(text, "empty", xalign=0.5, hexpand=True), 0, 0, cols, 1)

    # ── state changes
    def set_tab(self, t):
        self.tab = t
        self.cat = None
        self.state["tab"] = t
        self.fill()

    def set_cat(self, c):
        self.cat = c
        if self.entry.get_text():
            self.entry.set_text("")                    # fill() runs from "changed"
        else:
            self.fill()

    def set_tone(self, i):
        self.state["tone"] = i
        save_state(self.state)
        self.fill(keep_scroll=True)

    # ── selection
    def select(self, i):
        for c in self.cells:
            c.remove_css_class("selected")
        if not self.cells:
            self.sel = 0
            self.peek.set_label("")
            self.peek_name.set_label("")
            return
        self.sel = max(0, min(i, len(self.cells) - 1))
        cell = self.cells[self.sel]
        cell.add_css_class("selected")
        ch = cell.ch
        self.peek.set_css_classes(["peek"] + (["emo"] if self.tab == "Emoji" else []))
        self.peek.set_label(self.shown_value(ch) if self.tab != "Kaomoji" else "")
        self.peek.set_visible(self.tab != "Kaomoji")
        name = ch.name.capitalize() if self.tab != "Kaomoji" else f"{ch.value}   ·   {ch.group.lower()}"
        if self.tab in ("Symbols", "Unicode"):
            name += f"   U+{ord(ch.value[0]):04X}"
        self.peek_name.set_label(name)
        adj = self.scroll.get_vadjustment()
        ok, b = cell.compute_bounds(self.grid)
        if ok:
            top, bottom = b.get_y(), b.get_y() + b.get_height()
            if top < adj.get_value():
                adj.set_value(top)
            elif bottom > adj.get_value() + adj.get_page_size():
                adj.set_value(bottom - adj.get_page_size())

    def cell_at(self, x, y):
        w = self.grid.pick(x, y, Gtk.PickFlags.DEFAULT)
        while w is not None and w is not self.grid:
            if hasattr(w, "ch"):
                return w
            w = w.get_parent()
        return None

    def on_grid_click(self, g, _n, x, y):
        cell = self.cell_at(x, y)
        if cell is None:
            return
        self.select(self.cells.index(cell))
        if g.get_current_button() == Gdk.BUTTON_SECONDARY:
            self.menu_for(cell)
        elif g.get_current_button() == Gdk.BUTTON_PRIMARY:
            self.use(cell.ch, copy=False)

    # ── using a character
    def remember(self, ch):
        rec = [v for v in self.state["recent"].get(self.tab, []) if v != ch.value]
        self.state["recent"][self.tab] = [ch.value] + rec[: RECENTS - 1]
        save_state(self.state)

    def use(self, ch, copy=False, value=None):
        value = value or self.shown_value(ch)
        self.remember(ch)
        self.close()
        if copy:
            subprocess.run(["wl-copy", "--", value])
        else:
            threading.Thread(target=paste, args=(value, self.prev_win), daemon=True).start()

    def menu_for(self, cell):
        if self.menu:
            self.menu.popdown()
        ch = cell.ch
        pop = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.BOTTOM)
        pop.add_css_class("menu")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, width_request=220)
        pop.set_child(box)
        if ch.tones:
            row = Gtk.Box(spacing=2, margin_bottom=4, halign=Gtk.Align.CENTER)
            for v in ch.tones:
                if v:
                    b = pointer(Gtk.Button(label=v))
                    b.add_css_class("variant")
                    b.connect("clicked", lambda _b, v=v: (pop.popdown(), self.use(ch, value=v)))
                    row.append(b)
            box.append(row)

        def item(text, cb):
            b = pointer(Gtk.Button(label=text))
            b.add_css_class("item")
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda *_: (pop.popdown(), cb()))
            box.append(b)
            return b

        item("Put it in", lambda: self.use(ch))
        item("Copy", lambda: self.use(ch, copy=True))
        if self.tab != "Kaomoji":
            v = self.shown_value(ch)
            code = " ".join(f"U+{ord(c):04X}" for c in v)
            item(f"Copy code  {code}", lambda: (subprocess.run(["wl-copy", "--", code]), self.close()))
        pop.set_parent(cell)
        pop.connect("closed", lambda p: GLib.idle_add(self.drop_menu, p))
        self.menu = pop
        pop.popup()

    def drop_menu(self, pop):
        if self.menu is pop:
            self.menu = None
        pop.unparent()
        return False

    # ── show / hide
    def toggle(self):
        self.close() if self.win.get_visible() else self.show()
        return True

    def show(self):
        self.theme.load()                             # a new wallpaper's colours
        self.prev_win = active_window()             # the window it goes into
        self.entry.set_text("")
        self.cat = None
        self.fill()
        self.touch()
        if not PREVIEW:
            self.backdrop.present()
        self.win.present()
        # if the card didn't come up, don't leave its invisible catcher over the screen (it eats clicks)
        GLib.timeout_add(1500, lambda: (self.win.get_mapped() or self.backdrop.set_visible(False), False)[1])
        self.entry.grab_focus()

    def close(self):
        if self.menu:
            self.menu.popdown()
        save_state(self.state)
        self.win.set_visible(False)
        self.backdrop.set_visible(False)

    def touch(self):
        self.last_input = time.monotonic()

    def idle_check(self):
        if self.win.get_visible() and time.monotonic() - self.last_input > IDLE_CLOSE:
            self.close()
        return True

    # ── keys
    def on_key(self, _c, keyval, _code, state):
        self.touch()
        if self.menu is not None:
            return False
        name = Gdk.keyval_name(keyval) or ""
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        cols = COLS[self.tab]
        n = len(self.cells)
        if name == "Escape":
            if self.entry.get_text():
                self.entry.set_text("")
            else:
                self.close()
        elif name in ("Left", "Right") and shift:
            i = TABS.index(self.tab)
            self.set_tab(TABS[(i + (1 if name == "Right" else -1)) % len(TABS)])
        elif name in ("Tab", "ISO_Left_Tab"):
            cats = self.categories()
            if cats:
                i = cats.index(self.cat) if self.cat in cats else 0
                self.set_cat(cats[(i + (-1 if name == "ISO_Left_Tab" else 1)) % len(cats)])
        elif name in ("Left", "Right", "Up", "Down") and n:
            step = {"Left": -1, "Right": 1, "Up": -cols, "Down": cols}[name]
            j = self.sel + step
            if 0 <= j < n:
                self.select(j)
        elif name in ("Page_Down", "Page_Up") and n:
            self.select(self.sel + (cols * 4 if name == "Page_Down" else -cols * 4))
        elif name in ("Return", "KP_Enter"):
            if n:
                self.use(self.cells[self.sel].ch, copy=shift)
        elif name == "Menu" or (shift and name == "F10"):
            if n:
                self.menu_for(self.cells[self.sel])
        else:
            return False                               # typing goes to the search box
        return True

