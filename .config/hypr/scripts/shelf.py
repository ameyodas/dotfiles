#!/usr/bin/env python3
"""Shelf: a place to park files while you drag them between apps.

Drag a file to the right edge of the screen: a glass tray slides out, drop it there. Gather more
from anywhere, then drag them back out (one, or all at once from the handle) into any app that
takes dropped files. Files are only referenced, never moved or copied.

  right edge, middle       a 3 px strip catches drags; once there are files, a slim tab shows the count
  hover the tab / Super+K  open the tray (Super+K again, or moving away, closes it)
  row                      drag it out; double-click opens it; right-click: open, show in folder,
                           copy path, copy as file, send to phone (KDE Connect), remove
  handle (top)             drag every file out at once
The list lasts until you log out ($XDG_RUNTIME_DIR/shelf.json).
Runs as shelf.service; Super+K sends it SIGUSR1 (to the main process only).
"""
import os
import sys

# gtk4-layer-shell has to be loaded before libwayland-client: re-exec with it preloaded.
LS = "/usr/lib/libgtk4-layer-shell.so"
if "libgtk4-layer-shell" not in os.environ.get("LD_PRELOAD", "") and os.path.exists(LS):
    os.environ["LD_PRELOAD"] = (LS + " " + os.environ.get("LD_PRELOAD", "")).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)

os.environ.setdefault("GDK_WAYLAND_DISABLE", "ext_background_effect_manager_v1")

import json  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402
from gi.repository import Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

STATE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "shelf.json")
WAL_CSS = os.path.expanduser("~/.cache/wal/colors-waybar.css")
WIDTH = 280
CLOSE_MS = 700        # pointer away from the open tray this long: it closes
DWELL_MS = 250        # pointer resting on the edge strip this long: it opens


def log(msg):
    print(f"shelf: {msg}", flush=True)       # goes to the journal (journalctl --user -u shelf)

CSS = """
window.shelf-edge, window.shelf-edge > * { background: transparent; }
.tab {
  min-width: 16px; min-height: 46px;
  margin: 0;
  border-radius: 10px 0 0 10px;
  background: alpha(@background, 0.55);
  border: 1px solid alpha(@foreground, 0.10);
  border-right: none;
  color: alpha(@foreground, 0.70);
  font-family: "SF Pro Text"; font-size: 10px; font-weight: 700;
}
window.shelf { background: transparent; }
.tray {
  background: alpha(@background, 0.45);
  border: 1px solid alpha(@foreground, 0.10);
  border-right: none;
  border-radius: 16px 0 0 16px;
  color: @foreground;
  font-family: "SF Pro Text"; font-size: 12px;
  padding: 10px 8px 10px 10px;
}
.tray.dropping { background: alpha(@background, 0.60); border-color: alpha(@foreground, 0.35); }
.ttitle { font-weight: 700; font-size: 13px; }
.tcount { color: alpha(@foreground, 0.45); }
.hint { color: alpha(@foreground, 0.45); font-size: 11px; }
.empty { color: alpha(@foreground, 0.50); padding: 24px 8px; }
button.icon {
  min-width: 26px; min-height: 26px; padding: 0;
  border-radius: 999px; border: none; box-shadow: none; background: transparent;
  color: alpha(@foreground, 0.70);
  font-family: "Material Symbols Rounded"; font-size: 16px;
}
button.icon:hover { background: alpha(@foreground, 0.12); color: @foreground; }
.handle {
  border-radius: 10px; padding: 6px 8px;
  background: alpha(@foreground, 0.06);
  color: alpha(@foreground, 0.75); font-size: 11px; font-weight: 600;
}
.handle:hover { background: alpha(@foreground, 0.12); }
list { background: transparent; }
row.file { padding: 5px 6px; border-radius: 10px; background: transparent; }
row.file:hover { background: alpha(@foreground, 0.07); }
.fname { font-size: 12px; }
.fmeta { font-size: 10px; color: alpha(@foreground, 0.45); }
.thumb { border-radius: 6px; }
popover.menu > contents {
  background: alpha(@background, 0.97);
  border: 1px solid alpha(#ffffff, 0.12);
  border-radius: 12px; padding: 6px;
}
popover.menu button {
  background: transparent; border: none; box-shadow: none; border-radius: 8px;
  padding: 5px 12px; color: @foreground; font-weight: 500;
}
popover.menu button:hover { background: alpha(@foreground, 0.10); }
"""


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def file_list(paths):
    fl = Gdk.FileList.new_from_array([Gio.File.new_for_path(p) for p in paths])
    v = GObject.Value(Gdk.FileList, fl)
    return Gdk.ContentProvider.new_for_value(v)


def detach(cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Shelf(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.Shelf")
        self.files = []
        self.edge = self.tray = None
        self.close_timer = None
        self.dragging_in = False

    # --- state ---------------------------------------------------------------------------------
    def load(self):
        try:
            with open(STATE) as f:
                self.files = [p for p in json.load(f) if os.path.exists(p)]
        except (OSError, ValueError):
            self.files = []

    def save(self):
        try:
            with open(STATE, "w") as f:
                json.dump(self.files, f)
        except OSError:
            pass

    def add(self, paths):
        for p in paths:
            if p and os.path.exists(p) and p not in self.files:
                self.files.append(p)
        self.save()
        self.refresh()

    def remove(self, path):
        if path in self.files:
            self.files.remove(path)
        self.save()
        self.refresh()

    # --- windows -------------------------------------------------------------------------------
    def do_activate(self):
        prov = Gtk.CssProvider()
        try:
            wal = open(WAL_CSS).read()
        except OSError:
            wal = "@define-color background #101014;\n@define-color foreground #e6e6e6;\n"
        prov.load_from_string(wal + CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.hold()
        self.load()
        self.build_edge()
        self.build_tray()
        self.refresh()
        try:
            gi.require_version("GLibUnix", "2.0")
            from gi.repository import GLibUnix
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
        except (ImportError, ValueError):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)

    def layer(self, win, ns):
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, ns)
        LayerShell.set_layer(win, LayerShell.Layer.TOP)
        LayerShell.set_anchor(win, LayerShell.Edge.RIGHT, True)
        LayerShell.set_exclusive_zone(win, -1)

    def drop_target(self, widget, on_enter=None, name=""):
        t = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        t.set_preload(False)
        t.connect("drop", self.on_drop)
        t.connect("enter", lambda *_: (on_enter and on_enter(), Gdk.DragAction.COPY)[1])
        t.connect("leave", lambda *_: self.on_drag_leave())
        widget.add_controller(t)

    def build_edge(self):
        """The always-there part: a 3 px drag catcher, or the count tab once there are files."""
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("shelf-edge")
        self.layer(win, "shelf-edge")
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        box = Gtk.Box(halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
        self.catcher = Gtk.Box(width_request=3, height_request=180)
        self.tab = Gtk.Label(label="", valign=Gtk.Align.CENTER)
        self.tab.add_css_class("tab")
        box.append(self.catcher)
        box.append(self.tab)
        win.set_child(box)
        self.drop_target(box, self.open_for_drag, "edge")
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", self.on_edge_enter)
        hover.connect("leave", self.on_edge_leave)
        box.add_controller(hover)
        win.present()
        self.edge = win
        self.dwell = None

    def build_tray(self):
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("shelf")
        self.layer(win, "shelf")
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)   # never takes your typing
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=WIDTH)
        outer.add_css_class("tray")
        head = Gtk.Box(spacing=6)
        head.append(Gtk.Label(label="Shelf", xalign=0, css_classes=["ttitle"]))
        self.count = Gtk.Label(label="", xalign=0, hexpand=True, css_classes=["tcount"])
        head.append(self.count)
        clear = Gtk.Button(label="delete_sweep", tooltip_text="Clear the shelf (files stay where they are)",
                           css_classes=["icon"])
        clear.connect("clicked", lambda *_: (self.files.clear(), self.save(), self.refresh()))
        head.append(clear)
        close = Gtk.Button(label="close", tooltip_text="Close (Super+K)", css_classes=["icon"])
        close.connect("clicked", lambda *_: self.close())
        head.append(close)
        outer.append(head)

        self.handle = Gtk.Label(label="⠿  Drag all files out", xalign=0, css_classes=["handle"])
        src = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        src.connect("prepare", lambda *_: file_list(self.files) if self.files else None)
        src.connect("drag-begin", lambda *_: self.keep_open(True))
        src.connect("drag-end", lambda *_: self.keep_open(False))
        self.handle.add_controller(src)
        outer.append(self.handle)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", lambda _l, r: detach(["xdg-open", r.path]))
        sc = Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                propagate_natural_height=True, max_content_height=520)
        outer.append(sc)
        self.empty = Gtk.Label(label="Drop files here to keep them handy", css_classes=["empty"])
        outer.append(self.empty)
        outer.append(Gtk.Label(label="Drag a file out to drop it anywhere", xalign=0, css_classes=["hint"]))

        win.set_child(outer)
        self.outer = outer
        self.drop_target(outer, None, "tray")
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *_: self.cancel_close())
        hover.connect("leave", lambda *_: self.schedule_close())
        outer.add_controller(hover)
        self.tray = win

    def refresh(self):
        while (r := self.list.get_first_child()):
            self.list.remove(r)
        for p in self.files:
            self.list.append(self.row(p))
        n = len(self.files)
        self.count.set_text(f"· {n}" if n else "")
        self.tab.set_text(str(n))
        self.tab.set_visible(n > 0)
        self.catcher.set_visible(n == 0)
        self.empty.set_visible(n == 0)
        self.handle.set_visible(n > 1)

    def row(self, path):
        box = Gtk.Box(spacing=10)
        f = Gio.File.new_for_path(path)
        img = None
        try:
            info = f.query_info("standard::content-type,standard::icon,standard::size", 0, None)
            ctype, size = info.get_content_type(), info.get_size()
            if ctype and ctype.startswith("image/") and size < 40_000_000:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 72, 72, True)
                img = Gtk.Image.new_from_paintable(Gdk.Texture.new_for_pixbuf(pb))
                img.set_pixel_size(36)
                img.add_css_class("thumb")
            else:
                img = Gtk.Image.new_from_gicon(info.get_icon())
                img.set_pixel_size(32)
            meta = os.path.dirname(path).replace(os.path.expanduser("~"), "~") + "  ·  " + \
                (human(size) if not os.path.isdir(path) else "folder")       # folder first: it's what gets cut
        except (GLib.Error, TypeError):
            img, meta = Gtk.Image.new_from_icon_name("text-x-generic"), path
        box.append(img)
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        txt.append(Gtk.Label(label=os.path.basename(path), xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                             css_classes=["fname"]))
        txt.append(Gtk.Label(label=meta, xalign=0, ellipsize=Pango.EllipsizeMode.START, css_classes=["fmeta"]))
        box.append(txt)
        rm = Gtk.Button(label="close", tooltip_text="Remove from the shelf", css_classes=["icon"],
                        valign=Gtk.Align.CENTER)
        rm.connect("clicked", lambda *_: self.remove(path))
        box.append(rm)
        row = Gtk.ListBoxRow(child=box, css_classes=["file"])
        row.path = path
        row.set_tooltip_text(path)
        src = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        src.connect("prepare", lambda *_: file_list([path]))
        src.connect("drag-begin", lambda s, _d: (s.set_icon(Gtk.WidgetPaintable.new(img), 0, 0),
                                                 self.keep_open(True)))
        src.connect("drag-end", lambda *_: self.keep_open(False))
        row.add_controller(src)
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: self.menu(row, path))
        row.add_controller(click)
        return row

    def menu(self, row, path):
        pop = Gtk.Popover(css_classes=["menu"], has_arrow=False)
        pop.set_parent(row)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        items = [("Open", lambda: detach(["xdg-open", path])),
                 ("Show in folder", lambda: detach(["dolphin", "--select", path])),
                 ("Copy path", lambda: detach(["wl-copy", "--", path])),
                 ("Copy as file", lambda: detach(["sh", "-c", 'printf "%s" "$1" | wl-copy -t text/uri-list', "_",
                                                  Gio.File.new_for_path(path).get_uri()]))]
        if shutil.which("kdeconnect-cli"):
            items.append(("Send to phone", lambda: detach(["sh", "-c",
                'id=$(kdeconnect-cli -a --id-only | head -1); [ -n "$id" ] && kdeconnect-cli -d "$id" --share "$1" '
                '&& notify-send -a Shelf -u low "Sent to your phone" "$(basename "$1")" '
                '|| notify-send -a Shelf "No phone connected"', "_", path])))
        items.append(("Remove from shelf", lambda: self.remove(path)))
        for text, fn in items:
            b = Gtk.Button(label=text)
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda _b, fn=fn: (pop.popdown(), fn()))
            box.append(b)
        pop.set_child(box)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        self.keep_open(True)
        pop.connect("closed", lambda *_: self.keep_open(False))
        pop.popup()

    def on_edge_enter(self, *_):
        if self.dwell is None:
            self.dwell = GLib.timeout_add(DWELL_MS, self._dwell_open)

    def on_edge_leave(self, *_):
        if self.dwell is not None:
            GLib.source_remove(self.dwell)
            self.dwell = None

    def _dwell_open(self):
        self.dwell = None
        self.open()
        self.schedule_close()           # closes again unless the pointer moves onto the tray
        return False

    # --- open / close --------------------------------------------------------------------------
    def open(self):
        self.cancel_close()
        if not self.tray.get_visible():
            self.tray.present()

    def open_for_drag(self):
        self.dragging_in = True
        self.open()

    def close(self):
        self.cancel_close()
        self.tray.set_visible(False)

    def toggle(self):
        if self.tray.get_visible():
            self.close()
        else:
            self.open()
        return True                               # keep the signal handler

    def keep_open(self, on):
        self.pinned = on
        if on:
            self.cancel_close()

    def schedule_close(self):
        if getattr(self, "pinned", False) or self.dragging_in:
            return
        self.cancel_close()
        self.close_timer = GLib.timeout_add(CLOSE_MS, self._close_now)

    def _close_now(self):
        self.close_timer = None
        self.close()
        return False

    def cancel_close(self):
        if self.close_timer:
            GLib.source_remove(self.close_timer)
            self.close_timer = None

    # --- drops ---------------------------------------------------------------------------------
    def on_drop(self, _t, value, _x, _y):
        self.dragging_in = False
        self.outer.remove_css_class("dropping")
        paths = [f.get_path() for f in value.get_files() if f.get_path()]
        log(f"dropped {len(paths)} file(s)")
        self.add(paths)
        self.open()
        return True

    def on_drag_leave(self):
        # a drag passing over the edge without dropping: close again shortly
        if self.dragging_in:
            self.dragging_in = False
            self.schedule_close()


if __name__ == "__main__":
    sys.exit(Shelf().run([]))
