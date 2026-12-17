"""Where the island's information comes from: Hyprland (window title, fullscreen), playerctl
(media), osd.py's socket (volume, brightness, messages) and the notification bus. A mixin for Island."""
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from config import ART_CACHE, NOTE_CRIT_SECS, NOTE_SECS, OSD_SECS, RUNTIME, SOCK, TRACK_SECS
from paint import avg_colour, strip_markup, to_surface


class Sources:
    # ── Hyprland: focused window title and fullscreen state
    def start_hyprland(self):
        try:
            aw = json.loads(subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True,
                                           text=True, timeout=2).stdout or "{}")
            self.title = aw.get("title", "")
            self.active_addr = aw.get("address", "").removeprefix("0x")
            self.fullscreen = bool(aw.get("fullscreen", 0))
        except Exception:
            pass
        sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
        path = os.path.join(RUNTIME, "hypr", sig, ".socket2.sock")
        client = Gio.SocketClient()
        try:
            conn = client.connect(Gio.UnixSocketAddress.new(path), None)
        except GLib.Error as e:
            print("island: no Hyprland event socket:", e.message, file=sys.stderr)
            return
        self.hypr_conn = conn
        self.hypr_in = Gio.DataInputStream.new(conn.get_input_stream())
        self.hypr_in.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_hypr_line)

    def on_hypr_line(self, stream, res):
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:
            print("island: Hyprland event socket closed", file=sys.stderr)
            self.quit()
            return
        ev, _, data = line.partition(">>")
        if ev == "activewindow":
            self.title = data.partition(",")[2]
            self.update()
        elif ev == "activewindowv2":
            self.active_addr = data
        elif ev == "windowtitlev2":
            addr, _, title = data.partition(",")
            if addr == self.active_addr:
                self.title = title
                self.update()
        elif ev == "fullscreen":
            self.fullscreen = data.strip() == "1"
            self.update()
        elif ev in ("workspacev2", "focusedmonv2", "closewindow"):
            GLib.timeout_add(30, self.refresh_fullscreen)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_hypr_line)

    def refresh_fullscreen(self):
        def done(proc, res):
            try:
                _, out, _ = proc.communicate_utf8_finish(res)
                self.fullscreen = bool(json.loads(out or "{}").get("hasfullscreen"))
                self.update()
            except Exception:
                pass
        p = Gio.Subprocess.new(["hyprctl", "activeworkspace", "-j"], Gio.SubprocessFlags.STDOUT_PIPE)
        p.communicate_utf8_async(None, None, done)
        return False

    # ── media (playerctl follows every MPRIS player)
    FMT = "\x1f".join(["{{status}}", "{{playerName}}", "{{xesam:title}}", "{{xesam:artist}}",
                       "{{mpris:artUrl}}", "{{mpris:length}}"])

    def start_media(self):
        try:
            self.pc = Gio.Subprocess.new(["playerctl", "--follow", "metadata", "--format", self.FMT],
                                         Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return
        self.pc_in = Gio.DataInputStream.new(self.pc.get_stdout_pipe())
        self.pc_in.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_media_line)

    def on_media_line(self, stream, res):
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:                                  # playerctl quit: try again shortly
            GLib.timeout_add_seconds(3, lambda: (self.start_media(), False)[1])
            return
        f = line.split("\x1f")
        if len(f) < 6 or f[0] not in ("Playing", "Paused") or not (f[2] or f[3]):
            self.media = None
        else:
            old = self.media
            length = int(f[5]) / 1e6 if f[5].isdigit() else 0
            self.media = dict(status=f[0], player=f[1], title=f[2] or f[1], artist=f[3], length=length)
            changed = not old or (old["title"], old["artist"]) != (self.media["title"], self.media["artist"])
            if changed and old is not None and f[0] == "Playing":
                self.track_until = time.monotonic() + TRACK_SECS
            if changed:
                self.position, self.position_at = 0.0, time.monotonic()
            if f[4] != self.art_url:
                self.art_url = f[4]
                self.load_art(f[4])
            self.query_position()
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_media_line)
        self.update()

    def load_art(self, url):
        self.art, self.art_rgb = None, None
        if not url:
            return

        def work():
            path = None
            if url.startswith("file://"):
                path = urllib.parse.unquote(url[7:])
            elif url.startswith(("http://", "https://")):
                os.makedirs(ART_CACHE, exist_ok=True)
                path = os.path.join(ART_CACHE, hashlib.sha1(url.encode()).hexdigest())
                if not os.path.exists(path):
                    try:
                        with urllib.request.urlopen(url, timeout=5) as r, open(path + ".part", "wb") as f:
                            f.write(r.read())
                        os.replace(path + ".part", path)
                    except Exception:
                        return
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 160, 160, True)
            except Exception:
                return
            rgb = avg_colour(pb)

            def apply():
                if url == self.art_url:
                    self.art, self.art_rgb = to_surface(pb), rgb
                    self.area.queue_draw()
            GLib.idle_add(apply)
        threading.Thread(target=work, daemon=True).start()

    def query_position(self):
        def done(proc, res):
            try:
                _, out, _ = proc.communicate_utf8_finish(res)
                self.position, self.position_at = float(out.strip()), time.monotonic()
            except Exception:
                pass
        try:
            p = Gio.Subprocess.new(["playerctl", "position"],
                                   Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
            p.communicate_utf8_async(None, None, done)
        except GLib.Error:
            pass

    def media_position(self):
        if not self.media:
            return 0
        p = self.position
        if self.media["status"] == "Playing":
            p += time.monotonic() - self.position_at
        return min(p, self.media["length"] or p)

    # ── volume / brightness / messages from osd.py
    def start_osd_socket(self):
        try:
            os.unlink(SOCK)
        except FileNotFoundError:
            pass
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(SOCK)
        self.sock.setblocking(False)
        GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_osd)

    def on_osd(self, *_):
        try:
            while True:
                msg = json.loads(self.sock.recv(4096))
                msg["until"] = time.monotonic() + OSD_SECS
                self.osd = msg
        except BlockingIOError:
            pass
        except (OSError, ValueError):
            pass
        self.update()
        return True

    # ── notifications: watch Notify calls on the session bus (swaync still handles them)
    def start_notifications(self):
        try:
            addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
            mon = Gio.DBusConnection.new_for_address_sync(
                addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
            mon.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring",
                          "BecomeMonitor", GLib.Variant("(asu)", ([
                              "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"], 0)),
                          None, Gio.DBusCallFlags.NONE, -1, None)
            mon.add_filter(self.on_dbus)
            self.monitor = mon
        except GLib.Error as e:
            print("island: can't watch notifications:", e.message, file=sys.stderr)
        # swaync's own pop-ups would double up with the island's: inhibit them while we run
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        Gio.bus_watch_name(Gio.BusType.SESSION, "org.erikreider.swaync.cc", Gio.BusNameWatcherFlags.NONE,
                           lambda *_: self.swaync("AddInhibitor", GLib.Variant("(s)", ("island",))), None)

    def swaync(self, method, args=None):
        try:
            r = self.bus.call_sync("org.erikreider.swaync.cc", "/org/erikreider/swaync/cc",
                                   "org.erikreider.swaync.cc", method, args, None,
                                   Gio.DBusCallFlags.NONE, 300, None)
            return r.unpack()[0] if r and r.n_children() else None
        except GLib.Error:
            return None

    def on_dbus(self, conn, msg, incoming):
        # runs on GDBus's worker thread. Always drop the message: a monitor must never reply.
        try:
            if (msg.get_message_type() == Gio.DBusMessageType.METHOD_CALL
                    and msg.get_member() == "Notify"):
                b = msg.get_body()
                app, icon, summary, body = (b.get_child_value(i).get_string() for i in (0, 2, 3, 4))
                hints = b.get_child_value(6)
                image = self.hint_image(hints)
                urg = hints.lookup_value("urgency", None)
                entry = hints.lookup_value("desktop-entry", None)
                GLib.idle_add(self.on_notify, dict(
                    app=app, icon=icon, summary=strip_markup(summary), body=strip_markup(body),
                    image=image, urgency=urg.get_byte() if urg else 1,
                    entry=entry.get_string() if entry else ""))
        except Exception as e:
            print("island: bad notification:", e, file=sys.stderr)
        return None

    @staticmethod
    def hint_image(hints):
        for key in ("image-data", "image_data", "icon_data"):
            v = hints.lookup_value(key, None)
            if v is not None:
                try:
                    w, h, stride, alpha, bps, _ = (v.get_child_value(i).unpack() for i in range(6))
                    data = v.get_child_value(6).get_data_as_bytes()
                    pb = GdkPixbuf.Pixbuf.new_from_bytes(data, GdkPixbuf.Colorspace.RGB, alpha, bps, w, h, stride)
                    return pb.scale_simple(96, int(96 * h / w) or 1, GdkPixbuf.InterpType.BILINEAR) \
                        if w > 96 else pb.copy()
                except Exception:
                    pass
        for key in ("image-path", "image_path"):
            v = hints.lookup_value(key, None)
            if v is not None:
                return v.get_string()
        return None

    def icon_pixbuf(self, n):
        """A notification's picture: image data, an image path or an icon name."""
        img = n["image"]
        if isinstance(img, GdkPixbuf.Pixbuf):
            return img
        for name in (img, n["icon"]):
            if not name:
                continue
            if name.startswith("file://"):
                name = urllib.parse.unquote(name[7:])
            if name.startswith("/"):
                try:
                    return GdkPixbuf.Pixbuf.new_from_file_at_scale(name, 96, 96, True)
                except Exception:
                    continue
            pb = self.theme_icon(name)
            if pb:
                return pb
        if n["entry"]:
            info = Gio.DesktopAppInfo.new(n["entry"] + ".desktop")
            icon = info.get_icon() if info else None
            if isinstance(icon, Gio.ThemedIcon):
                for name in icon.get_names():
                    pb = self.theme_icon(name)
                    if pb:
                        return pb
        return None

    def theme_icon(self, name):
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        if not theme.has_icon(name):
            return None
        f = theme.lookup_icon(name, None, 64, 1, Gtk.TextDirection.NONE, 0).get_file()
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(f.get_path(), 64, 64, True) if f else None
        except Exception:
            return None

    def on_notify(self, n):
        if self.swaync("GetDnd") and n["urgency"] < 2:
            return False
        if not (n["summary"] or n["body"]):
            return False
        n["pic"] = to_surface(self.icon_pixbuf(n))
        n["until"] = time.monotonic() + (NOTE_CRIT_SECS if n["urgency"] >= 2 else NOTE_SECS)
        n["hold"] = False                                 # stays while the pointer is on it
        self.note = n
        self.update()
        return False
