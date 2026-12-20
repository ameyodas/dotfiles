"""The snippets card (Super+;): search, group chips and the list on the left; on the right exactly what
will be typed (edit it first if you like), a generator's value, or a box for a command. Enter pastes it
into the app you were in."""
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

import data  # noqa: E402
import transforms  # noqa: E402
from theme_css import LayerCard  # noqa: E402

# Tabler icons
EYE, EYE_OFF, REFRESH, FILE_EDIT = "", "", "", ""
CLIPBOARD, SELECTION = "\uea6f", "\uee6d"      # a transform's input: the clipboard / the selected text
BIG = 200_000           # bytes of input above which the list doesn't work out every transform's result
PREVIEW_MAX = 2000      # characters of a generator's value shown in the pane
SHOW_MAX = 20_000       # characters a text box shows: GTK freezes laying out hundreds of thousands
                        # (base64 of a screenshot); Paste and Copy still use the whole text
NAMES = {"Snippets": "snippets", "Shorthands": "shorthands", "Generators": "generators", "Transforms": "transforms"}


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Snippets")
        self.add_css_class("snip")
        self.items, self.current, self.texts = [], None, {}
        self.group = "All"
        self.original = None          # the text as filled in, to tell if it was edited
        self.cursor_mark = None       # where {cursor} / a shorthand's % puts the cursor
        self.value = None             # a generator's value (what Paste pastes)
        self.revealed = False
        self.cmd_ran, self.cmd_out = None, None
        self.prev_addr = ""
        self.source, self.input, self.results = "clipboard", (None, b""), {}
        self.full = {}          # text box -> the whole text, when it shows only the start

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.set_child(root)
        # a card like the clipboard's: rises in at the keyboard spot, a click outside closes it
        self.card = LayerCard(self, "snippets", app, (970, 560), on_outside=self.close)
        self.card.wrap()

        # ── left: search, groups, list ──
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.add_css_class("sidebar")
        side.set_size_request(400, -1)
        side.set_hexpand(False)
        self.search = Gtk.SearchEntry(placeholder_text="Search snippets, shorthands, generators…")
        self.search.connect("search-changed", lambda *_: self.refilter())
        self.search.connect("activate", lambda *_: self.paste())
        side.append(self.search)

        chips = Gtk.Box(spacing=5)
        chips.add_css_class("chips")
        self.chips = {}
        first = None
        for name in data.GROUPS:
            b = Gtk.ToggleButton(label=name)
            if first is None:
                first = b
                b.set_active(True)
            else:
                b.set_group(first)
            b.connect("toggled", self.on_chip, name)
            chips.append(b)
            self.chips[name] = b
        side.append(chips)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.listbox.set_filter_func(self.filter_row)
        # usable first: a transform that doesn't apply to this input goes below the rest
        self.listbox.set_sort_func(lambda a, b: (a.na - b.na) or (a.order - b.order))
        self.listbox.connect("row-selected", self.on_select)
        self.listbox.connect("row-activated", lambda *_: self.paste())
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.listbox)
        side.append(scroll)
        footer = Gtk.Box()
        footer.add_css_class("footer")
        self.count = Gtk.Label(xalign=0, hexpand=True)
        self.count.add_css_class("count")
        footer.append(self.count)
        side.append(footer)
        root.append(side)

        # ── right: what will be typed ──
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
        head.append(titles)
        self.edited = Gtk.Label(label="Edited · Paste uses your changes", visible=False, valign=Gtk.Align.START)
        self.edited.add_css_class("edited")
        head.append(self.edited)
        detail.append(head)

        self.stack = Gtk.Stack(vexpand=True)
        # text: a snippet or shorthand, filled in and editable
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14, right_margin=14,
                                 top_margin=12, bottom_margin=12)
        self.text.get_buffer().connect("changed", self.on_text_changed)
        tscroll = Gtk.ScrolledWindow()
        tscroll.add_css_class("pane")
        tscroll.set_child(self.text)
        self.stack.add_named(tscroll, "text")
        # gen: a generator's value (hidden for secrets until revealed) and what it is
        gen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        vscroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)   # long values scroll
        vscroll.add_css_class("pane")
        self.value_label = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.CHAR, selectable=True,
                                     margin_start=14, margin_end=14, margin_top=12, margin_bottom=12)
        self.value_label.add_css_class("secret")
        vscroll.set_child(self.value_label)
        gen.append(vscroll)
        self.about = Gtk.Label(xalign=0, wrap=True)
        self.about.add_css_class("about")
        gen.append(self.about)
        self.stack.add_named(gen, "gen")
        # cmd: a command box and what it printed
        cmd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.cmd = Gtk.Entry(placeholder_text="A command; Enter runs it in the focused terminal's folder")
        self.cmd.add_css_class("cmd")
        self.cmd.connect("activate", lambda *_: self.paste())
        cmd.append(self.cmd)
        self.cmd_error = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.cmd_error.add_css_class("problem")
        cmd.append(self.cmd_error)
        self.out = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14, right_margin=14,
                                top_margin=12, bottom_margin=12, vexpand=True)
        oscroll = Gtk.ScrolledWindow(vexpand=True)
        oscroll.add_css_class("pane")
        oscroll.set_child(self.out)
        cmd.append(oscroll)
        self.stack.add_named(cmd, "cmd")
        # xf: a transform: what it takes (clipboard / selection), and the result (editable)
        xf = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.xf_from = Gtk.Label(xalign=0, wrap=True)
        self.xf_from.add_css_class("about")
        xf.append(self.xf_from)
        self.xf_in = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=3,
                               ellipsize=Pango.EllipsizeMode.END, margin_start=14, margin_end=14, margin_top=10,
                               margin_bottom=10)
        self.xf_in.add_css_class("input")
        inbox = Gtk.Box()
        inbox.add_css_class("pane")
        inbox.append(self.xf_in)
        xf.append(inbox)
        self.xf_error = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.xf_error.add_css_class("problem")
        xf.append(self.xf_error)
        self.result = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14, right_margin=14,
                                   top_margin=12, bottom_margin=12)
        rscroll = Gtk.ScrolledWindow(vexpand=True)
        rscroll.add_css_class("pane")
        rscroll.set_child(self.result)
        xf.append(rscroll)
        self.stack.add_named(xf, "xf")
        empty = Gtk.Label(label="Nothing matches")
        empty.add_css_class("about")
        self.stack.add_named(empty, "empty")
        detail.append(self.stack)

        actions = Gtk.Box(spacing=8)
        self.hint = Gtk.Label(xalign=0, hexpand=True, valign=Gtk.Align.CENTER, ellipsize=Pango.EllipsizeMode.END,
                              tooltip_text="Enter  Paste\nShift+Enter  Copy\nCtrl+Tab  Next group\n"
                                           "Ctrl+E  Edit before pasting\nCtrl+Shift+E  Open the file\n"
                                           "Ctrl+R  New value (generators)\n"
                                           "Ctrl+L  Clipboard or selected text (transforms)\nEsc  Close")
        self.hint.add_css_class("hint")
        actions.append(self.hint)
        self.source_btn = self.icon_btn(CLIPBOARD, "", self.toggle_source)
        actions.append(self.source_btn)
        self.reveal_btn = self.icon_btn(EYE, "Show the value", self.toggle_reveal)
        actions.append(self.reveal_btn)
        self.regen_btn = self.icon_btn(REFRESH, "New value (Ctrl+R)", self.regenerate)
        actions.append(self.regen_btn)
        self.file_btn = self.icon_btn(FILE_EDIT, "Open the file it's in (Ctrl+Shift+E)", self.open_file)
        actions.append(self.file_btn)
        self.revert_btn = self.pill("Revert", self.revert)
        self.revert_btn.set_visible(False)
        actions.append(self.revert_btn)
        actions.append(self.pill("Copy", self.copy))
        paste = self.pill("Paste", self.paste)
        paste.add_css_class("primary")
        actions.append(paste)
        detail.append(actions)

        # the card keeps one width whatever is selected (as the clipboard card does)
        pane = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                  propagate_natural_height=True, hexpand=True)
        pane.set_child(detail)
        root.append(pane)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)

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

    def show_in(self, view, value):
        """Put value in a text box, or only its start if it's long (then the box is read-only and
        Paste / Copy use self.full[view])."""
        buf = view.get_buffer()
        if len(value) > SHOW_MAX:
            self.full[view] = value
            view.set_editable(False)
            buf.set_text(value[:SHOW_MAX] + f"…\n\n({len(value):,} characters, too long to show or edit here; "
                         "Paste and Copy use all of them)")
        else:
            self.full.pop(view, None)
            view.set_editable(True)
            buf.set_text(value)

    def box_text(self, view):
        if view in self.full:
            return self.full[view]
        buf = view.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def text_of(self, it):
        """A snippet's text, filled in (once per opening, so the list and the pane agree)."""
        if id(it) not in self.texts:
            self.texts[id(it)] = it["text"] if it.get("raw") else self.fill(it["text"])
        return self.texts[id(it)]

    def make_row(self, it, width):
        box = Gtk.Box(spacing=10)
        filled = "" if it["group"] == "Generators" else self.text_of(it)
        icon = Gtk.Label(label=it.get("icon") or data.icon(it, filled), width_chars=2)
        icon.add_css_class("kind")
        box.append(icon)
        key = Gtk.Label(label=it["key"], xalign=0, width_chars=width)
        key.add_css_class("key")
        box.append(key)
        what = it["desc"] if it["group"] == "Generators" or (it.get("desc") and "\n" in filled.strip()) \
            else data.preview(filled)
        lab = Gtk.Label(label=what, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, max_width_chars=34)
        lab.add_css_class("what")
        box.append(lab)
        row = Gtk.ListBoxRow()
        row.set_child(box)
        row.item, row.what, row.na = it, lab, False
        row.order = self.order = getattr(self, "order", 0) + 1
        if it["group"] == "Transforms":
            self.set_row_result(row)
        return row
        if it.get("private") or it.get("sensitive"):
            lock = Gtk.Label(label=data.LOCK)
            lock.add_css_class("lock")
            box.append(lock)

    # ── transforms ──
    def result_of(self, it, force=False):
        """(ok, result or reason) for this transform on the current input; worked out once per input.
        With a big input the list shows what each one does instead (force: work it out anyway)."""
        if id(it) not in self.results:
            text, raw = self.input
            if not raw:
                return False, "nothing selected" if self.source == "selection" else "the clipboard is empty"
            if len(raw) > BIG and not force:
                return None, it["desc"]
            self.results[id(it)] = transforms.apply(it["fn"], text, raw)
        return self.results[id(it)]

    def set_row_result(self, row):
        """The row shows the result; one that doesn't apply is dimmed, says why, and sorts below the rest."""
        ok, out = self.result_of(row.item)
        row.what.set_label(data.preview(out) if ok else out)
        row.na = ok is False
        (row.add_css_class if row.na else row.remove_css_class)("na")

    def load_input(self):
        self.input = data.read_input(self.source)
        self.results = {}
        i = 0
        while (row := self.listbox.get_row_at_index(i)) is not None:
            if row.item["group"] == "Transforms":
                self.set_row_result(row)
            i += 1
        self.listbox.invalidate_sort()

    def toggle_source(self):
        """Ctrl+L: the clipboard, or the text selected in your app (pasting replaces the selection)."""
        self.source = "selection" if self.source == "clipboard" else "clipboard"
        self.load_input()
        if self.current and self.current["group"] == "Transforms":
            self.on_select(self.listbox, self.listbox.get_selected_row())

    def show_source(self):
        sel = self.source == "selection"
        self.source_btn.set_label(SELECTION if sel else CLIPBOARD)
        self.source_btn.set_tooltip_text("Using the selected text: Ctrl+L for the clipboard" if sel
                                         else "Using the clipboard: Ctrl+L for the selected text")
        (self.source_btn.add_css_class if sel else self.source_btn.remove_css_class)("on")

    # ── opening: everything fresh ──
    def open(self):
        self.fill = data.Filler()                 # new {date}, {clip}, {branch}... for this opening
        self.texts = {}
        self.items = data.by_recent(data.load() + data.load_shorthands() + data.load_generators()
                                    + data.load_transforms())
        self.source = "clipboard"
        self.input, self.results = data.read_input(self.source), {}
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        width = max((len(it["key"]) for it in self.items), default=4)
        self.order = 0
        for it in self.items:
            self.listbox.append(self.make_row(it, width))
        self.group = "All"
        self.chips["All"].set_active(True)
        self.search.set_text("")
        self.cmd.set_text("")
        self.cmd_ran = self.cmd_out = None
        self.refilter()
        adj = self.listbox.get_parent().get_vadjustment() if isinstance(self.listbox.get_parent(), Gtk.Viewport) else None
        if adj:
            adj.set_value(0)
        self.card.show()
        self.search.grab_focus()

    def close(self):
        self.card.hide()

    # ── groups, search, moving ──
    def on_chip(self, button, name):
        if button.get_active():
            self.group = name
            self.refilter()

    def step_group(self, step):
        i = (data.GROUPS.index(self.group) + step) % len(data.GROUPS)
        self.chips[data.GROUPS[i]].set_active(True)

    def filter_row(self, row):
        it = row.item
        if self.group != "All" and it["group"] != self.group:
            return False
        q = self.search.get_text().strip().lower()
        if not q:
            return True
        hay = " ".join((it["key"], it.get("desc", ""), it["text"] if it.get("raw") else self.text_of(it))).lower()
        return all(w in hay for w in q.split())

    def visible_rows(self):
        rows, i = [], 0
        while (row := self.listbox.get_row_at_index(i)) is not None:
            if self.filter_row(row):
                rows.append(row)
            i += 1
        return rows

    def refilter(self):
        self.listbox.invalidate_filter()
        rows = self.visible_rows()
        n = len(rows)
        what = "items" if self.group == "All" else NAMES[self.group]
        self.count.set_label(f"{n} {what if n != 1 else what.rstrip('s')}")
        self.listbox.select_row(rows[0] if rows else None)
        if not rows:
            self.show_empty()

    def move(self, step):
        rows = self.visible_rows()
        if not rows:
            return
        cur = self.listbox.get_selected_row()
        i = rows.index(cur) if cur in rows else -1
        nxt = rows[max(0, min(len(rows) - 1, i + step))]
        self.listbox.select_row(nxt)
        adj = self.listbox.get_parent().get_vadjustment() if isinstance(self.listbox.get_parent(), Gtk.Viewport) else None
        if adj:
            ok, rect = nxt.compute_bounds(self.listbox)
            if ok:
                y, h = rect.get_y(), rect.get_height()
                if y < adj.get_value():
                    adj.set_value(y)
                elif y + h > adj.get_value() + adj.get_page_size():
                    adj.set_value(y + h - adj.get_page_size())

    # ── the right-hand pane ──
    def show_empty(self):
        self.current = None
        self.title.set_label("Snippets")
        self.meta.set_label("Nothing matches")
        self.stack.set_visible_child_name("empty")
        for b in (self.reveal_btn, self.regen_btn, self.file_btn, self.revert_btn, self.source_btn):
            b.set_visible(False)
        self.edited.set_visible(False)
        self.hint.set_label("")

    def on_select(self, _lb, row):
        if row is None:
            return self.show_empty()
        it = self.current = row.item
        self.title.set_label(it["key"])
        self.edited.set_visible(False)
        self.revert_btn.set_visible(False)
        self.reveal_btn.set_visible(False)
        self.regen_btn.set_visible(False)
        self.source_btn.set_visible(it["group"] == "Transforms")
        self.file_btn.set_visible(it["group"] in ("Snippets", "Shorthands"))
        if it["group"] == "Transforms":
            self.show_source()
            text, raw = self.input
            where = "the selected text" if self.source == "selection" else "the clipboard"
            self.meta.set_label("Transform  ·  " + it["desc"])
            if not raw:
                self.xf_from.set_label(f"From {where}")
                self.xf_in.set_label("(empty)")
            elif text is None:
                self.xf_from.set_label(f"From {where}  ·  {len(raw):,} bytes of data (an image?)")
                self.xf_in.set_label("(not text)")
            else:
                n = text.count("\n") + 1
                self.xf_from.set_label(f"From {where}  ·  {len(text):,} characters, {n} line{'s' if n != 1 else ''}")
                self.xf_in.set_label(text[:600])
            ok, out = self.result_of(it, force=True)
            self.xf_error.set_label(f"Doesn't apply: {out}" if not ok else "")
            self.xf_error.set_visible(not ok)
            self.show_in(self.result, out if ok else "")
            self.stack.set_visible_child_name("xf")
            self.hint.set_label("↵ Paste   ⇧↵ Copy   Ctrl+L clipboard / selection")
            return
        if it["group"] == "Generators" and it.get("make") is None:          # cmd
            self.meta.set_label("Generator  ·  a command's output")
            self.stack.set_visible_child_name("cmd")
            self.cmd_error.set_visible(False)
            self.hint.set_label("↵ in the box runs it, ↵ again pastes the output")
            return
        if it["group"] == "Generators":
            self.revealed = False
            self.regen_btn.set_visible(True)
            self.reveal_btn.set_visible(it["sensitive"])
            self.meta.set_label("Generator  ·  " + ("kept out of clipboard history" if it["sensitive"]
                                                    else "a new one each time"))
            self.about.set_label(it["desc"][:1].upper() + it["desc"][1:] + ".")
            self.regenerate()
            self.stack.set_visible_child_name("gen")
            self.hint.set_label("↵ Paste   ⇧↵ Copy   Ctrl+R new value")
            return
        where = ("private, snippets.local.toml" if it["private"] else "snippets.toml") if it["group"] == "Snippets" \
            else "the fish abbreviation, abbr.fish"
        self.meta.set_label(("Snippet" if it["group"] == "Snippets" else "Shorthand") + "  ·  " + where)
        text = self.text_of(it)
        before, mark, after = text.partition(data.CURSOR)
        after = after.replace(data.CURSOR, "")
        buf = self.text.get_buffer()
        self.original = None
        if self.cursor_mark:
            buf.delete_mark(self.cursor_mark)
            self.cursor_mark = None
        self.show_in(self.text, before + after)
        if mark and self.text not in self.full:     # keep track of the cursor spot through edits
            self.cursor_mark = buf.create_mark(None, buf.get_iter_at_offset(len(before)), True)
        self.original = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        self.stack.set_visible_child_name("text")
        self.hint.set_label("↵ Paste   ⇧↵ Copy   Ctrl+E edit   Ctrl+Tab group")

    def on_text_changed(self, buf):
        if self.original is None:
            return
        changed = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True) != self.original
        self.edited.set_visible(changed)
        self.revert_btn.set_visible(changed)

    def revert(self):
        if self.current and self.original is not None:
            row = self.listbox.get_selected_row()
            self.on_select(self.listbox, row)

    def regenerate(self):
        it = self.current
        if not it or it["group"] != "Generators" or it.get("make") is None:
            return
        self.value = data.make(it)
        self.show_value()

    def show_value(self):
        it = self.current
        hide = it["sensitive"] and not self.revealed
        v = self.value
        if not hide and len(v) > PREVIEW_MAX:          # e.g. base64 of an image: laying out all of it is slow
            v = v[:PREVIEW_MAX] + f"…\n\n({len(self.value):,} characters; Paste and Copy use all of them)"
        self.value_label.set_label("•" * min(len(self.value), 40) if hide else v)
        self.reveal_btn.set_label(EYE if hide else EYE_OFF)
        self.reveal_btn.set_tooltip_text("Show the value" if hide else "Hide the value")

    def toggle_reveal(self):
        if self.current and self.current.get("sensitive"):
            self.revealed = not self.revealed
            self.show_value()

    def open_file(self):
        it = self.current
        if it and it.get("file"):
            data.edit(it["file"])
            self.close()

    # ── paste / copy ──
    def payload(self):
        """(text, sensitive) for the selected row, or None (a command not run yet: run it first)."""
        it = self.current
        if not it:
            return None
        if it["group"] == "Generators" and it.get("make") is None:
            cmd = self.cmd.get_text().strip()
            if not cmd:
                self.cmd.grab_focus()
                return None
            if cmd != self.cmd_ran or self.cmd_out is None:
                self.run(cmd)
                return None
            return self.box_text(self.out), False
        if it["group"] == "Generators":
            return self.value, it["sensitive"]
        if it["group"] == "Transforms":
            if not self.result_of(it, force=True)[0]:
                return None
            return self.box_text(self.result), False
        buf = self.text.get_buffer()
        text = self.box_text(self.text)
        if self.cursor_mark:
            at = buf.get_iter_at_mark(self.cursor_mark).get_offset()
            text = text[:at] + data.CURSOR + text[at:]
        return text, False

    def run(self, cmd):
        """Run the command off the main loop; show what it printed (Enter again pastes it)."""
        self.cmd_error.set_visible(False)
        self.out.get_buffer().set_text("Running…")

        def work():
            ok, out = data.run_cmd(cmd)
            GLib.idle_add(done, ok, out)

        def done(ok, out):
            self.cmd_ran = cmd
            if ok:
                self.cmd_out = out
                self.show_in(self.out, out)
                self.hint.set_label("↵ again pastes this   ⇧↵ copies it")
            else:
                self.cmd_out = None
                self.out.get_buffer().set_text("")
                self.cmd_error.set_label(f"It failed: {out}")
                self.cmd_error.set_visible(True)
            return False

        threading.Thread(target=work, daemon=True).start()

    def paste(self):
        p = self.payload()
        if not p or not p[0]:
            return
        data.used(data.rid(self.current))
        self.close()
        data.type_text(p[0], p[1], addr=self.prev_addr, wait=False)

    def copy(self):
        p = self.payload()
        if not p or not p[0]:
            return
        data.used(data.rid(self.current))
        data.copy_text(p[0], p[1])
        self.close()
        subprocess.Popen(["notify-send", "-a", "Snippets", "-t", "2000", "-h",
                          "string:x-canonical-private-synchronous:snippets",
                          f"Copied “{self.current['key']}”" + (" (kept out of clipboard history)" if p[1] else "")])

    # ── keys ──
    def on_key(self, _ctrl, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        shift = state & Gdk.ModifierType.SHIFT_MASK
        editing = self.text.has_focus() or self.out.has_focus() or self.result.has_focus()
        in_cmd = self.cmd.has_focus()
        if keyval == Gdk.KEY_Escape:                         # editor -> search -> clear search -> close
            if editing or in_cmd:
                self.search.grab_focus()
            elif self.search.get_text():
                self.search.set_text("")
            else:
                self.close()
            return True
        if ctrl and keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.step_group(-1 if keyval == Gdk.KEY_ISO_Left_Tab or shift else 1)
            return True
        if editing or in_cmd:
            return False                                     # normal editing keys (Enter in the box runs it)
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self.move(1 if keyval == Gdk.KEY_Down else -1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.copy() if shift else self.paste()
            return True
        if ctrl and keyval in (Gdk.KEY_e, Gdk.KEY_E):
            if shift:
                self.open_file()
            elif self.stack.get_visible_child_name() == "text":
                self.text.grab_focus()
            elif self.stack.get_visible_child_name() == "xf":
                self.result.grab_focus()
            return True
        if ctrl and keyval in (Gdk.KEY_l, Gdk.KEY_L):
            if self.current and self.current["group"] == "Transforms":
                self.toggle_source()
            return True
        if ctrl and keyval in (Gdk.KEY_r, Gdk.KEY_R):
            self.regenerate()
            return True
        return False
