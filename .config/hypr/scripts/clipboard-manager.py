#!/usr/bin/env python3
"""Clipboard manager (Super+V): macOS-style history with a preview/edit pane.

Left : search + cliphist history (text rows, image thumbnails)
Right: preview of the selected entry - text is editable (edits are copied as-is,
       history isn't changed), images are shown large - plus info and actions.
Keys : type to search, Up/Down to move, Enter = Paste into the previous app,
       Shift+Enter = Copy only, Delete = remove, Ctrl+E = edit, Ctrl+O = open link/path,
       right-click = options, Esc = back / clear the search / close. Super+V again or a click outside closes it.
Extras: All/Text/Images/Links/Colours/Errors filter chips, Open (links -> browser, paths -> Dolphin),
       Send to phone (KDE Connect), Text from image (OCR into the editor), Clear all (press twice).
Smart : each entry knows what it is (link, colour, path, git commit, error, email: icon in the
       list) and offers what fits under the preview: QR code, Copy as RGB/HSL, Show in folder,
       Show commit, ... plus Ask Claude (Ctrl+K): explain, fix, translate, shorten, reply.
       Same detection and actions as the copy notifications (clip-actions.py).
Speed: runs resident (clipboard-manager.service, started with --daemon); Super+V only
       shows/hides the ready window over D-Bus, and new history is added on each open.
Looks: a card like Spotlight (theme_css.LayerCard): the shared design values (~/.cache/theme/gtk4.css).
"""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

# type detection and actions shared with the copy notifications (clip-actions.py)
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location(
    "clip_actions", os.path.join(os.path.dirname(os.path.realpath(__file__)), "clip-actions.py"))
clip = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clip)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from theme_css import LayerCard, Theme, popover_menu  # noqa: E402   the shared card and menu
layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with

APP_ID = "dev.ameyo.ClipboardManager"
# list icon (Tabler icons) and preview title per kind of text
KIND_ICON = {"url": "\ueade", "colour": "\ueb01", "path": "\ufaf7", "email": "\ueae5",
             "commit": "\ueab3", "error": "\uea05", None: "\ueb6e"}   # link palette folder-open mail git-commit alert-circle notes
KIND_TITLE = {"url": "Link", "colour": "Colour", "path": "Path", "email": "Email address",
              "commit": "Git commit", "error": "Error", None: "Text"}
ASK = [("explain", "Explain"), ("fix", "Fix"), ("translate", "Translate"), ("shorten", "Shorten"),
       ("reply", "Draft a reply"), ("ask", "Ask anything…")]
THUMBS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "cliphist-thumbs")
IMG_RE = re.compile(r"^\[\[ binary data ([0-9.]+ [KMG]?i?B) ([a-z0-9]+) ([0-9]+)x([0-9]+) \]\]$")

CSS = """
window.clip {
  /* the card frame (theme_css.LayerCard, shared .card) draws the glass, outline and corners */
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
.sidebar {
  background: @fill;
  border: none;            /* GTK's theme gives .sidebar its own edge line */
  box-shadow: none;
}
.sidebar entry.search, .sidebar searchentry {
  margin: 14px 12px 10px 12px;
  min-height: 34px;
  border-radius: var(--r-card);
  background: @fill;
  border: none;
  outline: none;
  box-shadow: none;
  color: @fg;
  font-weight: 700;
}
.sidebar entry.search > image:first-child { margin-left: 4px; margin-right: 10px; }   /* room between the magnifier and the text */
.sidebar list, .sidebar scrolledwindow, .sidebar viewport { background: transparent; }
.sidebar row {
  margin: 1px 12px;
  padding: 7px 10px;
  border-radius: var(--r-card);
  background: transparent;
  outline: none;
}
.sidebar row:hover { background: @hover; }
.sidebar row:selected { background: @selected; color: @fg; }
.sidebar row .kind { color: @text3; font-family: "tabler-icons"; font-size: 16px; }
.sidebar row image.thumb { border-radius: var(--r-chip); }
.count { color: @text3; font-size: 11px; margin: 8px 22px 14px 22px; }

.detail { padding: 14px 16px 14px 16px; }
.title { font-size: 15px; font-weight: 700; margin-top: 2px; }
.meta { color: @text2; font-size: 12px; }
.edited { color: @amber; font-size: 12px; }
.pane {
  background: @fill;
  border: none;
  border-radius: var(--r-card);
}
.pane textview, .pane textview text {
  background: transparent;
  color: @fg;
  font-family: "JetBrainsMono Nerd Font", monospace;
  font-size: 12px;
}
.pane picture { margin: 10px; }
.empty { color: @text3; font-size: 13px; }

button.pill {
  min-height: 30px;
  padding: 0 16px;
  border-radius: 999px;
  background: @selected;
  border: none;
  box-shadow: none;
  color: @fg;
  font-weight: 600;
}
button.pill:hover { background: @hover; }
button.primary { background: @fg; color: @bg; border-color: transparent; }
button.primary:hover { background: @hover; }
button.danger:hover { background: alpha(@red, 0.28); }
.hint { color: @text3; font-size: 11px; margin-left: 2px; }
.chips { margin: 0 12px 8px 12px; }
.chips button {
  min-height: 22px;
  padding: 2px 9px 0 9px;     /* same 24px, text 1px lower: GTK centres the font's line box, which
                                 leaves capitals sitting high, so this centres them by eye */
  border-radius: 999px;
  border: none;
  box-shadow: none;
  color: @fg;
  font-size: 11px;
  font-weight: 600;
}
.chips button { background: @fill; }
.chips button:hover { background: @hover; }
.chips button:checked { background: @selected; color: @fg; border-color: transparent; }
button.icon {
  min-width: 30px;
  min-height: 30px;
  padding: 0;
  border-radius: 999px;
  background: @selected;
  border: none;
  box-shadow: none;
  color: @fg;
  font-family: "tabler-icons";
  font-size: 16px;
}
button.icon:hover { background: @hover; }
button.icon.danger:hover { background: alpha(@red, 0.28); }
.footer { margin: 8px 12px 12px 22px; }
.footer .count { margin: 0; }
button.link {
  min-height: 22px;
  padding: 0 8px;
  border-radius: var(--r-chip);
  background: transparent;
  border: none;
  box-shadow: none;
  color: @text2;
  font-size: 11px;
}
button.link:hover { background: alpha(@red, 0.18); color: @fg; }
button.link.armed { background: alpha(@red, 0.35); color: @fg; }   /* pressed once: press again to delete */

/* what this entry is + what fits it (clip-actions.py) */
.smart button.mini, .smart menubutton > button {
  min-height: 23px;
  padding: 3px 12px 0 12px;   /* 26px tall, text 1.5px lower so it looks centred (see .chips) */
  border-radius: 999px;
  background: @fill;
  border: none;
  box-shadow: none;
  color: @fg;
  font-size: 12px;
  font-weight: 600;
}
.smart button.mini:hover, .smart menubutton > button:hover { background: @hover; }
.smart menubutton > button { background: @selected; }
.sidebar row .swatch { min-width: 14px; min-height: 14px; margin: 0 9px; border-radius: 999px; }
.title-swatch { min-width: 18px; min-height: 18px; border-radius: var(--r-chip); margin-top: 3px; }
popover.askmenu > contents {
  background: @solid;
  border: 1px solid @line;
  border-radius: var(--r-card);
  padding: 6px;
}
popover.askmenu button {
  background: transparent;
  border: none;
  box-shadow: none;
  border-radius: var(--r-chip);
  padding: 6px 12px;
  color: @fg;
  font-weight: 500;
}
popover.askmenu button:hover { background: @hover; }
"""


def run(args, data=None):
    return subprocess.run(args, input=data, capture_output=True).stdout


def history():
    """cliphist list -> [{id, kind, preview, ext, dims, size}] newest first."""
    out = run(["cliphist", "list"]).decode("utf-8", "replace")
    items = []
    for line in out.splitlines():
        cid, _, text = line.partition("\t")
        if not cid.isdigit() or text.startswith("<meta http-equiv="):
            continue
        m = IMG_RE.match(text)
        if m:
            items.append({"id": cid, "kind": "image", "preview": text, "size": m.group(1),
                          "ext": m.group(2), "dims": f"{m.group(3)}×{m.group(4)}"})
        else:
            label = " ".join(text.split())
            if label:
                items.append({"id": cid, "kind": "text", "preview": text, "label": label})
    return items


def small_thumb(item, size=72):
    """Square, centre-cropped thumbnail (cached) so every row is the same size."""
    small = os.path.join(THUMBS, "small", f"{item['id']}.png")
    if not os.path.exists(small):
        os.makedirs(os.path.dirname(small), exist_ok=True)
        pb = GdkPixbuf.Pixbuf.new_from_file(thumb_path(item))
        w, h = pb.get_width(), pb.get_height()
        side = min(w, h)
        pb = pb.new_subpixbuf((w - side) // 2, (h - side) // 2, side, side)
        pb.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR).savev(small, "png", [], [])
    return small


URL_RE = re.compile(r"^(https?://|www\.)\S+$", re.I)


def link_target(item):
    """'url' / 'path' / None for a text entry (single line only)."""
    if item["kind"] != "text":
        return None
    t = item["label"].strip()
    if " " in t:
        return None
    if URL_RE.match(t):
        return "url"
    if t.startswith(("/", "~/")) and os.path.exists(os.path.expanduser(t)):
        return "path"
    return None


def decode(cid):
    return run(["cliphist", "decode"], f"{cid}\t\n".encode())


def thumb_path(item):
    os.makedirs(THUMBS, exist_ok=True)
    path = os.path.join(THUMBS, f"{item['id']}.{item['ext']}")
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        with open(path, "wb") as f:
            f.write(decode(item["id"]))
    return path


_swatch_css = set()


def swatch_widget(rgb, css_class):
    """A small rounded box filled with a colour (one CSS class per colour, added on first use)."""
    hexs = "%02x%02x%02x" % rgb
    w = Gtk.Box()
    w.add_css_class(css_class)
    w.add_css_class("c-" + hexs)
    if hexs not in _swatch_css:
        _swatch_css.add(hexs)
        prov = Gtk.CssProvider()
        prov.load_from_string(f".c-{hexs} {{ background: #{hexs}; border: 1px solid alpha(#ffffff, 0.15); }}")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
    return w


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Clipboard")
        self.add_css_class("clip")
        self.items = history()
        self.current = None
        self.original_text = None

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.set_child(root)
        # a card like Spotlight: rises in at the keyboard spot, a click outside closes it
        self.card = LayerCard(self, "clipboard", app, (950, 560), on_outside=self.close)
        self.card.wrap()

        # ── left: search + list ──
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.add_css_class("sidebar")
        side.set_size_request(350, -1)
        self.search = Gtk.SearchEntry(placeholder_text="Search clipboard…")
        self.search.connect("search-changed", lambda *_: self.listbox.invalidate_filter() or self.select_first_visible())
        self.search.connect("activate", lambda *_: self.paste())
        side.append(self.search)

        chips = Gtk.Box(spacing=5)
        chips.add_css_class("chips")
        self.kind_filter = "all"
        first = None
        for key, label in (("all", "All"), ("text", "Text"), ("image", "Images"), ("link", "Links"),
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
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)     # right-click a row: what you can do with it
        right.connect("released", lambda _g, _n, x, y: self.menu_for(self.listbox.get_row_at_y(int(y))))
        self.listbox.add_controller(right)
        for item in self.items:
            self.listbox.append(self.make_row(item))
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
        self.title = Gtk.Label(xalign=0)
        self.title.add_css_class("title")
        self.meta = Gtk.Label(xalign=0)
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
        hint = Gtk.Label(label="↵ Paste   ⇧↵ Copy   ⌦ Delete   Ctrl+E Edit   Ctrl+K Ask Claude", xalign=0, hexpand=True,
                         valign=Gtk.Align.CENTER)
        hint.add_css_class("hint")
        actions.append(hint)
        self.revert_btn = self.pill("Revert", self.revert)
        self.revert_btn.set_visible(False)
        actions.append(self.revert_btn)
        self.ocr_btn = self.icon_btn("\uebc8", "Text from image", self.text_from_image)
        actions.append(self.ocr_btn)
        actions.append(self.icon_btn("\uea8a", "Send to phone", self.send_to_phone))
        delete = self.icon_btn("\ueb41", "Delete (Del)", self.delete)
        delete.add_css_class("danger")
        actions.append(delete)
        actions.append(self.pill("Copy", self.copy))
        paste = self.pill("Paste", self.paste)
        paste.add_css_class("primary")
        actions.append(paste)
        detail.append(actions)
        self.prev_addr = ""
        root.append(detail)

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
        fresh = history()
        have = {it["id"] for it in self.items}
        keep = {it["id"] for it in fresh}
        i = 0
        while (row := self.listbox.get_row_at_index(i)) is not None:      # drop entries deleted elsewhere
            if row.item["id"] not in keep:
                self.listbox.remove(row)
            else:
                i += 1
        new = [it for it in fresh if it["id"] not in have]                 # newest first
        for pos, it in enumerate(new):
            self.listbox.insert(self.make_row(it), pos)
        self.items = fresh
        self.update_count()

    def open(self):
        """Every open starts fresh: All chip, empty search, top of the list, no leftover edits."""
        self.refresh()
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

    def make_row(self, item):
        box = Gtk.Box(spacing=10)
        if item["kind"] == "image":
            try:
                pic = Gtk.Image.new_from_file(small_thumb(item))
            except Exception:
                pic = Gtk.Image.new_from_icon_name("image-x-generic")
            pic.set_pixel_size(32)
            pic.add_css_class("thumb")
            box.append(pic)
            lab = Gtk.Label(label=f"Image  ·  {item['dims']}", xalign=0, hexpand=True)
        else:
            c = clip.classify(item["label"], deep=False)
            kind = item["tkind"] = c[0] if c else None
            rgb = clip.colour(item["label"].strip())[0] if kind == "colour" else None
            if rgb:
                icon = swatch_widget(rgb, "swatch")
                icon.set_valign(Gtk.Align.CENTER)
            else:
                icon = Gtk.Label(label=KIND_ICON.get(kind, "notes"))
                icon.add_css_class("kind")
                icon.set_size_request(32, -1)
            box.append(icon)
            lab = Gtk.Label(label=item["label"], xalign=0, hexpand=True)
        lab.set_ellipsize(Pango.EllipsizeMode.END)
        lab.set_max_width_chars(30)
        box.append(lab)
        row = Gtk.ListBoxRow()
        row.set_child(box)
        row.item = item
        return row

    def on_chip(self, button, key):
        if button.get_active():
            self.kind_filter = key
            self.listbox.invalidate_filter()
            self.select_first_visible()

    def filter_row(self, row):
        it = row.item
        kf = getattr(self, "kind_filter", "all")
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
        self.count.set_label(f"{len(self.items)} items")

    # ── selection / preview ──
    def on_select(self, _lb, row):
        if row is None:
            return self.show_empty()
        it = self.current = row.item
        self.edited.set_visible(False)
        self.revert_btn.set_visible(False)
        self.ocr_btn.set_visible(it["kind"] == "image")
        if it["kind"] == "image":
            self.title.set_label("Image")
            self.meta.set_label(f"{it['dims']}  ·  {it['ext'].upper()}  ·  {it['size']}")
            self.picture.set_filename(thumb_path(it))
            self.stack.set_visible_child_name("image")
            self.update_smart(None)
        else:
            data = decode(it["id"]).decode("utf-8", "replace")
            self.original_text = data
            self.text.get_buffer().set_text(data)
            self.title.set_label("Text")
            self.set_text_meta(data)
            self.stack.set_visible_child_name("text")
            self.edited.set_visible(False)
            self.update_smart(data)

    def set_text_meta(self, data):
        n, w = len(data), len(data.split())
        lines = data.count("\n") + (1 if data and not data.endswith("\n") else 0)
        self.meta.set_label(f"{n} character{'s' if n != 1 else ''}  ·  {w} word{'s' if w != 1 else ''}"
                            f"  ·  {lines} line{'s' if lines != 1 else ''}")

    def show_empty(self):
        self.current = None
        self.ocr_btn.set_visible(False)
        self.update_smart(None)
        self.title.set_label("Clipboard")
        self.meta.set_label("Nothing matches" if self.search.get_text() else "Copy something to see it here")
        self.stack.set_visible_child_name("empty")

    def on_text_changed(self, buf):
        if self.current and self.current["kind"] == "text" and self.original_text is not None:
            now = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
            self.set_text_meta(now)
            changed = now != self.original_text
            self.edited.set_visible(changed)
            self.revert_btn.set_visible(changed)
            if changed:                                    # quick look while typing (no repo search)
                self.update_smart(now, deep=False)

    def revert(self):
        if self.original_text is not None:
            self.text.get_buffer().set_text(self.original_text)

    # ── what this entry is, and what fits it ──
    def current_text(self):
        buf = self.text.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def update_smart(self, text, deep=True, keep_title=False):
        """Kind tag, title, colour swatch and the buttons that fit (None: image / nothing)."""
        child = self.smart_buttons.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.smart_buttons.remove(child)
            child = nxt
        self.title_swatch.set_visible(False)
        if not text or not text.strip():
            self.smart.set_visible(False)
            self.smart_kind = None
            return
        c = clip.classify(text, deep=deep)
        kind = self.smart_kind = c[0] if c else None
        self.smart.set_visible(True)
        self.ask_btn.set_visible(True)
        if not keep_title:
            self.title.set_label(KIND_TITLE.get(kind, "Text"))
        if kind == "commit":
            self.meta.set_label(c[1])                      # repo: subject
        if kind == "colour":
            rgb, _ = clip.colour(text.strip())
            import colorsys
            h, l, sat = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
            self.meta.set_label("#%02x%02x%02x  ·  rgb(%d, %d, %d)" % (rgb + rgb)
                                + f"  ·  hsl({round(h * 360)}, {round(sat * 100)}%, {round(l * 100)}%)")
            sw = self.title_swatch.get_first_child()
            if sw:
                self.title_swatch.remove(sw)
            self.title_swatch.append(swatch_widget(rgb, "title-swatch"))
            self.title_swatch.set_visible(True)
        for aid, label in (c[3] if c else []):
            b = Gtk.Button(label=label)
            b.add_css_class("mini")
            b.connect("clicked", lambda _b, a=aid: self.smart_action(a))
            self.smart_buttons.append(b)

    def smart_action(self, aid):
        text = self.current_text() if self.stack.get_visible_child_name() == "text" else ""
        if not text.strip():
            return
        self.close()
        clip.act(aid, text, getattr(self, "smart_kind", None) or "")

    # ── actions ──
    def copy(self, close=True):
        it = self.current
        if not it:
            return False
        if self.stack.get_visible_child_name() == "text":      # text, edited text, or text from an image
            buf = self.text.get_buffer()
            data = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True).encode()
            subprocess.run(["wl-copy"], input=data)
        else:
            subprocess.run(["wl-copy", "--type", f"image/{'jpeg' if it['ext'] in ('jpg', 'jpeg') else it['ext']}"],
                           input=decode(it["id"]))
        if close:
            self.close()
        return True

    def paste(self):
        """Copy, hide, then paste into the app that was focused before Super+V."""
        if not self.copy(close=True):
            return
        # hypr/scripts/paste.sh: Ctrl+Shift+V in terminals, Ctrl+V elsewhere, pressed by Hyprland
        paste = os.path.expanduser("~/.config/hypr/scripts/paste.sh")
        subprocess.Popen([paste, "key", self.prev_addr], start_new_session=True)

    def open_item(self):
        it = self.current
        kind = link_target(it) if it else None
        if not kind:
            return
        target = it["label"].strip()
        if kind == "url" and target.lower().startswith("www."):
            target = "https://" + target
        if kind == "path":
            target = os.path.expanduser(target)
            cmd = ["dolphin", target] if os.path.isdir(target) else ["xdg-open", target]
        else:
            cmd = ["xdg-open", target]
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.close()

    def notify(self, title, body=""):
        subprocess.Popen(["notify-send", "-a", "Clipboard", "-i", "edit-paste", "-t", "2500", "-h", "string:x-canonical-private-synchronous:copied", title, body])

    def send_to_phone(self):
        it = self.current
        if not it:
            return
        ids = run(["kdeconnect-cli", "-a", "--id-only"]).decode().split()
        if not ids:
            self.notify("Phone not connected", "Open KDE Connect on your phone (same Wi-Fi) and try again.")
            return
        if self.stack.get_visible_child_name() == "text":
            buf = self.text.get_buffer()
            ok = subprocess.run(["kdeconnect-cli", "-d", ids[0], "--share-text",
                                 buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)]).returncode == 0
        else:
            ok = subprocess.run(["kdeconnect-cli", "-d", ids[0], "--share", thumb_path(it)]).returncode == 0
        name = run(["kdeconnect-cli", "-d", ids[0], "--name"]).decode().strip() or "phone"
        self.notify(f"Sent to {name}" if ok else "Couldn't send to phone")

    def text_from_image(self):
        it = self.current
        if not it or it["kind"] != "image":
            return
        png = run(["magick", thumb_path(it), "-resize", "200%", "png:-"])
        text = run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"], png).decode("utf-8", "replace").strip()
        if not text:
            self.notify("No text found in this image")
            return
        self.original_text = text
        self.text.get_buffer().set_text(text)
        self.title.set_label("Text from image")
        self.set_text_meta(text)
        self.stack.set_visible_child_name("text")
        self.ocr_btn.set_visible(False)
        self.update_smart(text, keep_title=True)

    def menu_for(self, row):
        """Right-click (or the Menu key) on an item: every action, with its key."""
        if row is None:
            return
        self.listbox.select_row(row)
        it = self.current
        text = bool(it) and it["kind"] == "text"
        self.menu = popover_menu(row, [
            ("\uea6f", "Paste", self.paste, "Enter"),
            ("\uea7a", "Copy", self.copy, "Shift+Enter"),
            ("\ueb04", "Edit", self.text.grab_focus, "Ctrl+E") if text else None,
            ("\uea99", "Open", self.open_item, "Ctrl+O") if it and link_target(it) else None,
            ("\uf6d7", "Ask Claude…", self.ask_btn.popup, "Ctrl+K") if self.ask_btn.get_visible() else None,
            ("\ueb41", "Delete", self.delete, "Delete", True),
        ])
        self.menu.connect("closed", lambda *_: setattr(self, "menu", None))

    def clear_all(self):
        """Press twice: the first press arms it (red, "Click again"), like removing a wallpaper."""
        n = len(self.items)
        if not n:
            return
        if time.monotonic() - self.armed_clear > 4:
            self.armed_clear = time.monotonic()
            self.clear_btn.add_css_class("armed")
            self.clear_btn.set_label(f"Click again to delete all {n}")
            GLib.timeout_add_seconds(4, self.disarm_clear)
            return
        self.disarm_clear()
        run(["cliphist", "wipe"])
        self.refresh()
        self.select_first_visible()

    def disarm_clear(self):
        self.armed_clear = 0
        self.clear_btn.remove_css_class("armed")
        self.clear_btn.set_label("Clear all")
        return False

    def delete(self):
        row = self.listbox.get_selected_row()
        if not row:
            return
        it = row.item
        run(["cliphist", "delete"], f"{it['id']}\t{it['preview']}\n".encode())
        rows = self.visible_rows()
        idx = rows.index(row) if row in rows else 0
        self.listbox.remove(row)
        self.items = [i for i in self.items if i["id"] != it["id"]]
        self.update_count()
        rows = self.visible_rows()
        self.listbox.select_row(rows[min(idx, len(rows) - 1)] if rows else None)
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
            self.close()
            return True
        if in_text:
            return False                                   # normal editing keys
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self.move(1 if keyval == Gdk.KEY_Down else -1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.copy() if state & Gdk.ModifierType.SHIFT_MASK else self.paste()
            return True
        if ctrl and keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self.open_item()
            return True
        if ctrl and keyval in (Gdk.KEY_k, Gdk.KEY_K) and self.ask_btn.get_visible():
            self.ask_btn.popup()
            return True
        if keyval == Gdk.KEY_Delete:
            self.delete()
            return True
        if ctrl and keyval in (Gdk.KEY_e, Gdk.KEY_E) and self.current and self.current["kind"] == "text":
            self.text.grab_focus()
            return True
        return False


class App(Gtk.Application):
    def __init__(self, daemon=False):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None
        self.daemon = daemon
        self.theme = None

    def load_css(self):
        """The shared design values + this card's CSS; cheap, so it runs on every open (a new
        wallpaper's colours show up next time)."""
        if self.theme is None:
            self.theme = Theme(CSS)
        self.theme.load()

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()                       # stay resident when the window is hidden
        self.load_css()
        self.win = Window(self)           # build once; opening is then instant
        self.win.set_hide_on_close(True)

    def do_activate(self):
        if self.daemon:                   # started by the service: stay hidden
            self.daemon = False
            return
        if self.win.get_visible():        # Super+V again: hide (toggle)
            self.win.close()
            return
        self.load_css()
        try:
            import json
            active = json.loads(run(["hyprctl", "-j", "activewindow"]) or b"{}")
            self.win.prev_addr = active.get("address", "")
        except Exception:
            self.win.prev_addr = ""
        self.win.open()


if __name__ == "__main__":
    sys.exit(App(daemon="--daemon" in sys.argv).run(sys.argv[:1]))
