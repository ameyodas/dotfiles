"""The clipboard window: search, filter chips, history list, keys and resident show / hide."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from actions import ActionsMixin  # noqa: E402
from history import entries  # noqa: E402
from preview import PreviewMixin  # noqa: E402
from rows import make_row  # noqa: E402
from theme_css import LayerCard  # noqa: E402

ASK = [("explain", "Explain"), ("fix", "Fix"), ("translate", "Translate"), ("shorten", "Shorten"),
       ("reply", "Draft a reply"), ("ask", "Ask anything…")]


class Window(PreviewMixin, ActionsMixin, Gtk.ApplicationWindow):
    HINT = "↵ Paste   ⇧↵ Copy   ·   right-click for more"

    def __init__(self, app):
        super().__init__(application=app, title="Clipboard")
        self.add_css_class("clip")
        self.items = entries()
        self.current = None
        self.original_text = None
        self.marked = []          # rows marked for the paste queue, in the order they were marked

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.set_child(root)
        # a card like Spotlight: rises in at the keyboard spot, a click outside closes it
        self.card = LayerCard(self, "clipboard", app, (970, 560), on_outside=self.close)   # fixed width (see root.append(pane))
        self.card.wrap()

        # ── left: search + list ──
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.add_css_class("sidebar")
        side.set_size_request(400, -1)
        side.set_hexpand(False)          # the rows' labels stretch; without this the whole column did too
        self.search = Gtk.SearchEntry(placeholder_text="Search clipboard…")
        self.search.connect("search-changed", lambda *_: self.listbox.invalidate_filter() or self.select_first_visible())
        self.search.connect("activate", lambda *_: self.paste())
        side.append(self.search)

        chips = Gtk.Box(spacing=5)
        chips.add_css_class("chips")
        self.kind_filter = "all"
        first = None
        for key, label in (("all", "All"), ("pinned", "Pinned"), ("text", "Text"), ("image", "Images"), ("link", "Links"),
                           ("colour", "Colours"), ("error", "Errors")):
            b = Gtk.ToggleButton(label=label)
            if first is None:
                first = self.chip_all = b
                b.set_active(True)
            else:
                b.set_group(first)
            b.connect("toggled", self.on_chip, key)
            chips.append(b)
        side.append(chips)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.listbox.set_filter_func(self.filter_row)
        self.listbox.connect("row-selected", self.on_select)
        self.listbox.connect("row-activated", lambda *_: self.paste())
        ctrl_click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)   # Ctrl+click a row: mark it for the paste queue
        ctrl_click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctrl_click.connect("pressed", self.on_ctrl_click)
        self.listbox.add_controller(ctrl_click)
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)     # right-click a row: what you can do with it
        right.connect("released", lambda _g, _n, x, y: self.menu_for(self.listbox.get_row_at_y(int(y))))
        self.listbox.add_controller(right)
        for item in self.items:
            self.listbox.append(make_row(item))
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.listbox)
        side.append(scroll)
        footer = Gtk.Box(spacing=6)
        footer.add_css_class("footer")
        self.count = Gtk.Label(xalign=0, hexpand=True, valign=Gtk.Align.CENTER)
        self.count.add_css_class("count")
        footer.append(self.count)
        self.clear_btn = clear = Gtk.Button(label="Clear all")
        clear.add_css_class("link")
        clear.connect("clicked", lambda *_: self.clear_all())
        footer.append(clear)
        self.armed_clear = 0
        self.menu = None
        side.append(footer)
        root.append(side)

        # ── right: info + preview + actions ──
        detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True)
        detail.add_css_class("detail")
        head = Gtk.Box(spacing=10)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("title")
        self.meta = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.meta.add_css_class("meta")
        titles.append(self.title)
        titles.append(self.meta)
        self.title_swatch = Gtk.Box(visible=False, valign=Gtk.Align.START)
        head.append(self.title_swatch)
        head.append(titles)
        self.edited = Gtk.Label(label="Edited · Copy uses your changes", visible=False, valign=Gtk.Align.START)
        self.edited.add_css_class("edited")
        head.append(self.edited)
        detail.append(head)

        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_css_class("pane")   # not "card": that's the frame every card shares
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14, right_margin=14,
                                 top_margin=12, bottom_margin=12)
        self.text.get_buffer().connect("changed", self.on_text_changed)
        tscroll = Gtk.ScrolledWindow()
        tscroll.set_child(self.text)
        self.stack.add_named(tscroll, "text")
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        self.stack.add_named(self.picture, "image")
        empty = Gtk.Label(label="Clipboard history is empty")
        empty.add_css_class("empty")
        self.stack.add_named(empty, "empty")
        detail.append(self.stack)

        self.smart = Gtk.Box(spacing=6)
        self.smart.add_css_class("smart")
        self.smart_buttons = Gtk.Box(spacing=6)
        self.smart.append(self.smart_buttons)
        self.smart.append(Gtk.Box(hexpand=True))
        # the label as its own child: with label= GtkMenuButton also reserves room for a dropdown
        # arrow (this theme draws none), which pushed the text off-centre
        self.ask_btn = Gtk.MenuButton(tooltip_text="Ask Claude about this (Ctrl+K)")
        self.ask_btn.set_child(Gtk.Label(label="Ask Claude"))
        pop = Gtk.Popover(has_arrow=False)
        pop.add_css_class("askmenu")
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for aid, label in ASK:
            b = Gtk.Button(label=label)
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda _b, a=aid: (pop.popdown(), self.smart_action(a)))
            menu.append(b)
        pop.set_child(menu)
        self.ask_btn.set_popover(pop)
        self.ask_btn.set_direction(Gtk.ArrowType.UP)   # the menu button decides: open upward
        self.smart.append(self.ask_btn)
        detail.append(self.smart)

        actions = Gtk.Box(spacing=8)
        # short, so it doesn't widen the card; every action and its key is in the right-click menu
        self.hint = hint = Gtk.Label(label=self.HINT, xalign=0, hexpand=True, valign=Gtk.Align.CENTER,
                         tooltip_text="Enter  Paste\nShift+Enter  Copy\nDelete  Delete\nCtrl+P  Pin / unpin\n"
                                      "Ctrl+E  Edit\nCtrl+O  Open\nCtrl+K  Ask Claude\n"
                                      "Ctrl+Space  Mark for the paste queue (Enter queues the marked)\nEsc  Close")
        hint.add_css_class("hint")
        hint.set_ellipsize(Pango.EllipsizeMode.END)
        actions.append(hint)
        self.revert_btn = self.pill("Revert", self.revert)
        self.revert_btn.set_visible(False)
        actions.append(self.revert_btn)
        self.ocr_btn = self.icon_btn("\uebc8", "Text from image", self.text_from_image)
        actions.append(self.ocr_btn)
        actions.append(self.icon_btn("\uea8a", "Send to phone", self.send_to_phone))
        self.pin_btn = self.icon_btn("\uec9c", "Pin: keep it until you unpin it (Ctrl+P)", self.toggle_pin)
        actions.append(self.pin_btn)
        delete = self.icon_btn("\ueb41", "Delete (Del)", self.delete)
        delete.add_css_class("danger")
        actions.append(delete)
        actions.append(self.pill("Copy", self.copy))
        paste = self.pill("Paste", self.paste)
        paste.add_css_class("primary")
        actions.append(paste)
        detail.append(actions)
        self.prev_addr = ""
        # The card keeps one width whatever is selected: the right side sits in a box that never asks
        # for more room (no scrollbar is shown), so long titles shorten with … instead of widening it
        pane = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                  propagate_natural_height=True, hexpand=True)
        pane.set_child(detail)
        root.append(pane)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)

        self.update_count()
        self.select_first_visible()
        self.search.grab_focus()

    # ── resident mode: refresh + show / hide ──
    def refresh(self):
        """Bring the list up to date with cliphist without rebuilding it."""
        fresh = entries()
        have = {it["id"] for it in self.items}
        keep = {it["id"] for it in fresh}
        i = 0
        while (row := self.listbox.get_row_at_index(i)) is not None:      # drop entries deleted elsewhere
            if row.item["id"] not in keep:
                self.listbox.remove(row)
            else:
                i += 1
        for pos, it in enumerate(fresh):                                    # pins first, then newest first
            if it["id"] not in have:
                self.listbox.insert(make_row(it), pos)
        self.items = fresh
        self.update_count()

    def open(self):
        """Every open starts fresh: All chip, empty search, top of the list, no leftover edits."""
        self.refresh()
        self.clear_marks()
        self.kind_filter = "all"
        self.chip_all.set_active(True)
        self.search.set_text("")
        self.listbox.invalidate_filter()
        self.select_first_visible()
        # re-selecting the same row emits nothing in BROWSE mode, so reload the preview explicitly
        # (drops unsaved edits and "Text from image" results)
        self.on_select(self.listbox, self.listbox.get_selected_row())
        adj = self.listbox.get_parent().get_vadjustment() if isinstance(self.listbox.get_parent(), Gtk.Viewport) else None
        if adj:
            adj.set_value(0)
        self.card.show()
        self.search.grab_focus()

    def close(self):
        self.card.hide()

    # ── building blocks ──
    def icon_btn(self, icon, tip, cb):
        b = Gtk.Button(label=icon, tooltip_text=tip, valign=Gtk.Align.CENTER)
        b.add_css_class("icon")
        b.connect("clicked", lambda *_: cb())
        return b

    def pill(self, label, cb):
        b = Gtk.Button(label=label)
        b.add_css_class("pill")
        b.connect("clicked", lambda *_: cb())
        return b

    def on_chip(self, button, key):
        if button.get_active():
            self.kind_filter = key
            self.listbox.invalidate_filter()
            self.select_first_visible()

    def filter_row(self, row):
        it = row.item
        kf = getattr(self, "kind_filter", "all")
        if kf == "pinned" and not it.get("pinned"):
            return False
        if kf == "text" and it["kind"] != "text":
            return False
        if kf == "image" and it["kind"] != "image":
            return False
        if kf == "link" and it.get("tkind") not in ("url", "path", "email"):   # things you can open
            return False
        if kf in ("colour", "error") and it.get("tkind") != kf:
            return False
        q = self.search.get_text().strip().lower()
        if not q:
            return True
        hay = it.get("label", "") if it["kind"] == "text" else f"image {it['dims']} {it['ext']}"
        return q in hay.lower()

    def visible_rows(self):
        rows, i = [], 0
        while (row := self.listbox.get_row_at_index(i)) is not None:
            if row.get_child_visible() and self.filter_row(row):
                rows.append(row)
            i += 1
        return rows

    def select_first_visible(self):
        rows = self.visible_rows()
        self.listbox.select_row(rows[0] if rows else None)
        if not rows:
            self.show_empty()

    def update_count(self):
        pinned = sum(1 for it in self.items if it.get("pinned"))
        n = len(self.items)
        self.count.set_label(f"{n} item{'s' if n != 1 else ''}" + (f"  ·  {pinned} pinned" if pinned else ""))

    def rebuild(self, select_id=None):
        """Fill the list again from scratch (after pinning or unpinning), keeping the filter and search."""
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        self.items = entries()
        for it in self.items:
            self.listbox.append(make_row(it))
        self.update_count()
        rows = self.visible_rows()
        pick = next((r for r in rows if r.item["id"] == select_id), rows[0] if rows else None)
        self.listbox.select_row(pick)
        if pick is None:
            self.show_empty()


    def move(self, step):
        rows = self.visible_rows()
        if not rows:
            return
        cur = self.listbox.get_selected_row()
        i = rows.index(cur) if cur in rows else -1
        nxt = rows[max(0, min(len(rows) - 1, i + step))]
        self.listbox.select_row(nxt)
        nxt.grab_focus() if self.listbox.get_focus_child() else None
        adj = self.listbox.get_parent().get_vadjustment() if isinstance(self.listbox.get_parent(), Gtk.Viewport) else None
        if adj:
            ok, rect = nxt.compute_bounds(self.listbox)
            if ok:
                y, h = rect.get_y(), rect.get_height()
                if y < adj.get_value():
                    adj.set_value(y)
                elif y + h > adj.get_value() + adj.get_page_size():
                    adj.set_value(y + h - adj.get_page_size())

    def on_key(self, _ctrl, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        in_text = self.text.has_focus()
        if self.menu is not None:                          # the menu handles its own keys
            return False
        if keyval == Gdk.KEY_Menu or (keyval == Gdk.KEY_F10 and state & Gdk.ModifierType.SHIFT_MASK):
            self.menu_for(self.listbox.get_selected_row())
            return True
        if keyval == Gdk.KEY_Escape:                       # editor -> search -> clear search -> close
            if in_text:
                self.search.grab_focus()
                return True
            if self.search.get_text():
                self.search.set_text("")
                return True
            if self.marked:
                self.clear_marks()
                return True
            self.close()
            return True
        if in_text:
            return False                                   # normal editing keys
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self.move(1 if keyval == Gdk.KEY_Down else -1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.marked:
                self.queue_marked()
            else:
                self.copy() if state & Gdk.ModifierType.SHIFT_MASK else self.paste()
            return True
        if ctrl and keyval == Gdk.KEY_space:
            self.toggle_mark(self.listbox.get_selected_row())
            return True
        if ctrl and keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self.open_item()
            return True
        if ctrl and keyval in (Gdk.KEY_k, Gdk.KEY_K) and self.ask_btn.get_visible():
            self.ask_btn.popup()
            return True
        if ctrl and keyval in (Gdk.KEY_p, Gdk.KEY_P):
            self.toggle_pin()
            return True
        if keyval == Gdk.KEY_Delete:
            self.delete()
            return True
        if ctrl and keyval in (Gdk.KEY_e, Gdk.KEY_E) and self.current and self.current["kind"] == "text":
            self.text.grab_focus()
            return True
        return False

