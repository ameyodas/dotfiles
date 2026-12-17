"""The window: header, the drawn board, the detail panel and the keyboard handling."""
from gi.repository import Adw, Gdk, GLib, Graphene, Gtk, Pango

import hypr_binds as binds   # the binds, shared with the command palette
from data import GAP, MOD_LABEL, MOD_ORDER, MOD_SYMS, U, Layout, board, mods_text, model
from editing import EditMixin
from theme_css import LayerCard
from widgets import KeyButton, button, label


class Window(EditMixin, Gtk.ApplicationWindow):
    def __init__(self, app, shot=None):
        super().__init__(application=app, title="Keyboard shortcuts")
        self.add_css_class("kb")
        if shot:
            self.add_css_class("shot")
        if shot:                          # --shot renders a plain window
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
        # a card like Spotlight: rises in, a click outside closes it (too tall for the usual spot: it's
        # centred under the bar instead)
        self.card = None
        if not shot:
            self.card = LayerCard(self, "keybinds", app, (1180, 800), on_outside=self.close)
            self.card.wrap()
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
        self.search = Gtk.SearchEntry(placeholder_text="Search shortcuts…  Ctrl+F")
        self.search.add_css_class("search")
        self.search.connect("search-changed", lambda e: self.set_query(e.get_text()))
        self.search.connect("stop-search", lambda e: (e.set_text(""), self.set_focus(None)))
        head.append(self.search)
        head.append(button("\ueb0b", ("icon",), lambda: self.edit("new"), "New shortcut"))
        head.append(button("\ueb55", ("icon",), self.close, "Close (Esc)"))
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
            row.append(button("\ueb04", ("icon",), lambda it=it: self.edit(it), "Edit"))
            row.append(button("\ueb41", ("icon", "danger"), lambda it=it: self.delete(it), "Delete"))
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
