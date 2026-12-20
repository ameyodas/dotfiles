"""What you can do with an entry: copy, paste, open, send to phone, OCR, pin, menu, delete, clear.

ActionsMixin is mixed into window.Window; it only uses widgets and state the window builds.
"""
import os
import subprocess
import time

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib  # noqa: E402

import pins  # noqa: E402
from history import decode, history, link_target, run, thumb_path  # noqa: E402
from theme_css import popover_menu  # noqa: E402   the shared menu

DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name


class ActionsMixin:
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
        # desk/actions/paste.sh: Ctrl+Shift+V in terminals, Ctrl+V elsewhere, pressed by Hyprland
        paste = [DESK, "paste"]
        subprocess.Popen([*paste, "key", self.prev_addr], start_new_session=True)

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
            ("\ued5f", "Unpin", self.toggle_pin, "Ctrl+P") if it and it.get("pinned")
            else ("\uec9c", "Pin", self.toggle_pin, "Ctrl+P"),
            ("\ueb41", "Delete", self.delete, "Delete", True),
        ])
        self.menu.connect("closed", lambda *_: setattr(self, "menu", None))

    def toggle_pin(self):
        """Pin: the entry moves out of the history into the pinned ones (what the pane shows, so an
        edited text is pinned as edited). Unpin: it goes back to the top of the history."""
        it = self.current
        if not it:
            return
        if it.get("pinned"):
            data = pins.unpin(it["id"])
            if data:
                run(["cliphist", "store"], data)
            self.rebuild()
            top = next((r for r in self.visible_rows() if not r.item.get("pinned")), None)
            if top:
                self.listbox.select_row(top)
            return
        if it["kind"] == "text" and self.stack.get_visible_child_name() == "text":
            data = self.current_text().encode()
        else:
            data = decode(it["id"])
        if not data:
            return
        new = pins.pin(it, data)
        run(["cliphist", "delete"], f"{it['id']}\t{it['preview']}\n".encode())
        self.rebuild(new)

    def clear_all(self):
        """Press twice: the first press arms it (red, "Click again"), like removing a wallpaper.
        Pinned entries stay."""
        n = sum(1 for it in self.items if not it.get("pinned"))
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
        if it.get("pinned"):                                # Delete on a pin: gone for good, along with
            pins.unpin(it["id"])                            # the history's hidden copies of it (pastes)
            for h in history():
                if pins.hides_from_history(h, [it]):
                    run(["cliphist", "delete"], f"{h['id']}\t{h['preview']}\n".encode())
        else:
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
