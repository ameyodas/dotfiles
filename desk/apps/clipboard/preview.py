"""The right-hand pane: preview / editor for the selected entry, and what fits it (smart buttons).

PreviewMixin is mixed into window.Window; it only uses widgets and state the window builds.
"""
import colorsys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from detect import clip  # noqa: E402
from history import decode, thumb_path  # noqa: E402
from rows import swatch_widget  # noqa: E402

KIND_TITLE = {"url": "Link", "colour": "Colour", "path": "Path", "email": "Email address",
              "commit": "Git commit", "error": "Error", None: "Text"}


class PreviewMixin:
    def on_select(self, _lb, row):
        if row is None:
            return self.show_empty()
        it = self.current = row.item
        self.show_pin_state(it)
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

    def show_pin_state(self, it):
        """The pin button: lit while the entry is pinned; its tooltip says what a click does."""
        on = bool(it and it.get("pinned"))
        self.pin_btn.set_sensitive(it is not None)
        self.pin_btn.set_label("\ued5f" if on else "\uec9c")      # pinned-off / pin
        self.pin_btn.set_tooltip_text("Unpin: back into the history (Ctrl+P)" if on
                                      else "Pin: keep it until you unpin it (Ctrl+P)")
        (self.pin_btn.add_css_class if on else self.pin_btn.remove_css_class)("on")

    def show_empty(self):
        self.current = None
        self.show_pin_state(None)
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
