#!/usr/bin/env python3
"""Downloads: when a file finishes arriving in ~/Downloads, one quiet notification offers Open,
Show in folder and Put on shelf (the right-edge shelf, Super+K), so it's ready to drag into a chat
or an upload. Several files landing together share one notification.

A file counts as finished when its browser's partial file (.part, .crdownload…) is gone and its size
has stopped changing. Only files that appear in the folder itself are noticed (downloads, saves, curl);
files you move in from another folder, hidden files and sub-folders are left alone.

Event-driven (Gio file monitor), runs as downloads.service. Toggle: Spotlight > "Downloads notification".
Folder: xdg-user-dir DOWNLOAD (override for tests: DOWNLOADS_DIR=/some/dir).
"""
import os
import subprocess
import sys
import threading

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

TEMP = (".part", ".crdownload", ".download", ".partial", ".opdownload", ".tmp", "~")
SETTLE_MS = 1200      # quiet this long (no size change, no partial file) = finished
GATHER_MS = 1500      # files finishing this close together share one notification
SHELF = ["gdbus", "call", "--session", "--dest", "dev.ameyo.Shelf", "--object-path", "/dev/ameyo/Shelf",
         "--method", "org.freedesktop.Application.ActivateAction", "add"]


def folder():
    d = os.environ.get("DOWNLOADS_DIR")
    if not d:
        try:
            d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True).stdout.strip()
        except OSError:
            d = ""
    return d or os.path.expanduser("~/Downloads")


def human(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def detach(cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def gvariant_paths(paths):
    return "[<[" + ", ".join("'" + p.replace("\\", "\\\\").replace("'", "\\'") + "'" for p in paths) + "]>]"


def icon_for(path):
    ctype, _ = Gio.content_type_guess(path, None)
    if ctype and ctype.startswith("image/") and os.path.getsize(path) < 20 << 20:
        return path                                   # the picture itself as the icon
    return Gio.content_type_get_generic_icon_name(ctype) or "folder-download" if ctype else "folder-download"


def announce(paths):
    """One notification for these files; blocks until it's answered or dismissed (run in a thread)."""
    paths = [p for p in paths if os.path.isfile(p)]
    if not paths:
        return
    if len(paths) == 1:
        p = paths[0]
        title, body, icon = "Downloaded", f"{esc(os.path.basename(p))}  ·  {human(os.path.getsize(p))}", icon_for(p)
        acts = ["-A", "open=Open", "-A", "folder=Show in folder", "-A", "shelf=Put on shelf"]
    else:
        names = [os.path.basename(p) for p in paths]
        body = "\n".join(esc(n) for n in names[:4]) + (f"\nand {len(names) - 4} more" if len(names) > 4 else "")
        title, icon = f"{len(paths)} files downloaded", "folder-download"
        acts = ["-A", "folder=Show in folder", "-A", "shelf=Put them on the shelf"]
    try:
        out = subprocess.run(["notify-send", "-a", "Downloads", "-i", icon, "-u", "low", *acts, "--wait",
                              title, body], capture_output=True, text=True).stdout.strip()
    except OSError:
        return
    if out == "open":
        detach(["xdg-open", paths[0]])
    elif out == "folder":
        detach(["dolphin", "--select", *paths])
    elif out == "shelf":
        r = subprocess.run(SHELF + [gvariant_paths(paths), "{}"], capture_output=True, text=True)
        if r.returncode != 0:
            detach(["notify-send", "-a", "Downloads", "-i", "dialog-warning", "The shelf isn't running",
                    "Turn it on with setup.sh (Shelf), or start shelf.service"])


class Watcher:
    def __init__(self, root):
        self.root = root
        self.pending = {}         # path -> (size last seen, timer id)
        self.done = {}            # path -> (size, mtime) already announced
        self.batch, self.batch_timer = [], None
        self.mon = Gio.File.new_for_path(root).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.mon.connect("changed", self.on_event)

    def wanted(self, path):
        name = os.path.basename(path)
        return os.path.dirname(path) == self.root and not name.startswith(".") and not name.endswith(TEMP)

    def on_event(self, _mon, f, other, ev):
        E = Gio.FileMonitorEvent
        if ev == E.RENAMED and other:                 # name.part -> name, name.crdownload -> name
            self.watch(other.get_path())
        elif ev in (E.CREATED, E.CHANGES_DONE_HINT, E.CHANGED) and f:
            p = f.get_path()
            if p in self.pending or ev == E.CREATED:  # only files that appeared here, not old ones edited
                self.watch(p)
        elif ev in (E.DELETED, E.MOVED_OUT) and f:
            self.forget(f.get_path())

    def watch(self, path):
        if not path or not self.wanted(path):
            return
        size, timer = self.pending.get(path, (-1, None))
        if timer:
            GLib.source_remove(timer)
        self.pending[path] = (size, GLib.timeout_add(SETTLE_MS, self.check, path))

    def forget(self, path):
        _, timer = self.pending.pop(path, (-1, None))
        if timer:
            GLib.source_remove(timer)
        self.done.pop(path, None)

    def check(self, path):
        last, _ = self.pending.get(path, (-1, None))
        try:
            st = os.stat(path)
        except OSError:
            self.pending.pop(path, None)
            return False
        if not os.path.isfile(path):
            self.pending.pop(path, None)
            return False
        partial = any(os.path.exists(path + t) for t in TEMP[:5])
        if partial or st.st_size == 0 or st.st_size != last:   # still arriving: look again later
            self.pending[path] = (st.st_size, GLib.timeout_add(SETTLE_MS, self.check, path))
            return False
        self.pending.pop(path, None)
        if self.done.get(path) == (st.st_size, st.st_mtime):
            return False
        self.done[path] = (st.st_size, st.st_mtime)
        self.batch.append(path)
        if self.batch_timer:
            GLib.source_remove(self.batch_timer)
        self.batch_timer = GLib.timeout_add(GATHER_MS, self.flush)
        return False

    def flush(self):
        self.batch_timer = None
        paths, self.batch = self.batch, []
        print(f"downloads: {len(paths)} finished: {', '.join(os.path.basename(p) for p in paths)}", flush=True)
        threading.Thread(target=announce, args=(paths,), daemon=True).start()
        return False


def main():
    root = os.path.realpath(folder())
    if not os.path.isdir(root):
        print(f"downloads: no folder at {root}", file=sys.stderr)
        return 0
    w = Watcher(root)  # noqa: F841   kept alive by the loop's reference to its monitor
    print(f"downloads: watching {root}", flush=True)
    GLib.MainLoop().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
