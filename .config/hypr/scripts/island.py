#!/usr/bin/env python3
"""Dynamic island: one pill at the top centre of the bar that changes shape for what is happening.

  rest           the focused window's title (it replaces waybar's centre module); while music
                 plays, the album art and moving bars sit on either side of it
  hover          (while a player is open) grows into a now-playing card: art, title, artist,
                 progress, previous / play-pause / next
  song change    shows the new song for a few seconds
  volume, brightness, palette and caffeine messages
                 a slider / short message (hypr/scripts/osd.py sends them here)
  notification   app, summary and body for a few seconds; click opens the notification centre,
                 right-click dismisses it. swaync still keeps every notification in its centre;
                 while the island runs, its own pop-ups are switched off with an inhibitor.

Everything is drawn with cairo on one fixed-size transparent layer surface, so the pill can
morph smoothly (spring animation) without resizing the surface. Only the pill takes clicks.
Colours come from the pywal palette and follow the wallpaper.
Runs as island.service; hypr/scripts/island.sh on/off switches between it and the old setup.
"""
import os
import sys

# gtk4-layer-shell has to be loaded before libwayland-client: re-exec with it preloaded.
LS = "/usr/lib/libgtk4-layer-shell.so"
if "libgtk4-layer-shell" not in os.environ.get("LD_PRELOAD", "") and os.path.exists(LS):
    os.environ["LD_PRELOAD"] = (LS + " " + os.environ.get("LD_PRELOAD", "")).strip()
    os.execv(sys.executable, [sys.executable] + sys.argv)
# GTK 4.24 + Hyprland: an empty background-effect would switch off the layer blur
os.environ.setdefault("GDK_WAYLAND_DISABLE", "ext_background_effect_manager_v1")

import colorsys  # noqa: E402
import functools  # noqa: E402
import hashlib  # noqa: E402
import html  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("PangoCairo", "1.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

HOME = os.path.expanduser("~")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCK = os.path.join(RUNTIME, "island.sock")          # osd.py sends volume/brightness/messages here
WAL = f"{HOME}/.cache/wal/colors.json"
ART_CACHE = f"{HOME}/.cache/island/art"
SCRIPTS = f"{HOME}/.config/hypr/scripts"

SURF_W, SURF_H = 640, 200     # the transparent surface; the pill is drawn inside it
TOP = 10                      # same as waybar's margin-top, so the resting pill sits in the bar
REST_H = 28                   # waybar's height
FONT = "SF Pro Text"
ICON_FONT = "JetBrainsMono Nerd Font Propo"

OSD_SECS, NOTE_SECS, NOTE_CRIT_SECS, TRACK_SECS = 1.6, 5.0, 9.0, 3.5
HOVER_DELAY, LEAVE_DELAY = 0.30, 0.25

GLYPH = {"volume": "󰕾", "volume-low": "󰖀", "volume-mute": "󰝟", "brightness": "󰃠",
         "music": "󰎆", "prev": "󰒮", "next": "󰒭", "play": "󰐊", "pause": "󰏤", "bell": "󰂚"}
# swayosd-style icon names that callers pass with messages
ICON_NAMES = {"object-select-symbolic": "󰄬", "window-close-symbolic": "󰅖",
              "dialog-warning-symbolic": "󰀦", "caffeine-cup-empty": "󰛊", "caffeine-cup-full": "󰅶",
              "display-brightness-symbolic": "󰃠"}


# ── colours ──────────────────────────────────────────────────────────────────────────────
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class Palette:
    bg = (0.08, 0.08, 0.1)
    fg = (0.93, 0.93, 0.95)
    accent = (0.75, 0.8, 0.95)

    def load(self):
        try:
            with open(WAL) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        self.bg = hex_rgb(d["special"]["background"])
        self.fg = hex_rgb(d["special"]["foreground"])
        # same pick as wal-border.py: the most characterful swatch, evened out, a little brighter
        sw = [hex_rgb(d["colors"][f"color{i}"]) for i in range(1, 7)]
        best = max(sw, key=lambda c: (lambda h, l, s: s * (1 - abs(l - 0.55)))(*colorsys.rgb_to_hls(*c)))
        h, l, s = colorsys.rgb_to_hls(*best)
        self.accent = colorsys.hls_to_rgb(h, min(max(l, 0.66), 0.78), min(max(s, 0.35), 0.6))


PAL = Palette()


def lively(rgb):
    """A colour from album art that reads well on the dark pill."""
    h, l, s = colorsys.rgb_to_hls(*rgb)
    return colorsys.hls_to_rgb(h, min(max(l, 0.62), 0.75), min(max(s, 0.4), 0.75))


# ── drawing helpers ──────────────────────────────────────────────────────────────────────
def rounded(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


_measure_ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))


def layout(cr, text, size, weight=500, family=FONT, width=None, lines=1, markup=False):
    lay = PangoCairo.create_layout(cr or _measure_ctx)
    fd = Pango.FontDescription.from_string(family)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    if markup:
        lay.set_markup(text, -1)
    else:
        lay.set_text(text, -1)
    if width:
        lay.set_width(int(width * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        if lines > 1:
            lay.set_wrap(Pango.WrapMode.WORD_CHAR)
            lay.set_height(-lines)
    return lay


@functools.lru_cache(maxsize=512)
def text_size(text, size, weight=500, family=FONT):
    w, h = layout(None, text, size, weight, family).get_pixel_size()
    return w, h


def draw_text(cr, text, x, y, size, rgb, alpha=1.0, weight=500, family=FONT, width=None,
              lines=1, align="left"):
    lay = layout(cr, text, size, weight, family, width, lines)
    w, h = lay.get_pixel_size()
    if align == "right":
        x -= w
    elif align == "center":
        x -= w / 2
    cr.set_source_rgba(*rgb, alpha)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, lay)
    return w, h


def to_surface(pb):
    """GdkPixbuf -> cairo surface (once, on the main thread), for drawing pictures."""
    if pb is None:
        return None
    fmt = Gdk.MemoryFormat.R8G8B8A8 if pb.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
    tex = Gdk.MemoryTexture.new(pb.get_width(), pb.get_height(), fmt, pb.read_pixel_bytes(),
                                pb.get_rowstride())
    dl = Gdk.TextureDownloader.new(tex)
    dl.set_format(Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED)    # = cairo ARGB32 on little-endian
    data, stride = dl.download_bytes()
    return cairo.ImageSurface.create_for_data(bytearray(data.get_data()), cairo.FORMAT_ARGB32,
                                              tex.get_width(), tex.get_height(), stride)


def draw_image(cr, surf, x, y, size, radius, alpha=1.0):
    """A picture filling a rounded square (cropped to fit, like object-fit: cover)."""
    if surf is None:
        return
    iw, ih = surf.get_width(), surf.get_height()
    cr.save()
    rounded(cr, x, y, size, size, radius)
    cr.clip()
    cr.translate(x, y)
    sc = size / min(iw, ih)
    cr.scale(sc, sc)
    cr.set_source_surface(surf, (min(iw, ih) - iw) / 2, (min(iw, ih) - ih) / 2)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint_with_alpha(alpha)
    cr.restore()


def avg_colour(pb):
    try:
        tiny = pb.scale_simple(1, 1, GdkPixbuf.InterpType.BILINEAR)
        px = tiny.get_pixels()
        return lively((px[0] / 255, px[1] / 255, px[2] / 255))
    except Exception:
        return None


def clock(secs):
    secs = max(0, int(secs))
    return f"{secs // 60}:{secs % 60:02d}"


def strip_markup(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(s).strip()


# ── spring animation ─────────────────────────────────────────────────────────────────────
class Spring:
    """Damped spring towards a target: a slight overshoot, like the real thing."""

    def __init__(self, v, k=300.0, damping=27.0):
        self.v = self.target = float(v)
        self.vel = 0.0
        self.k, self.d = k, damping

    def step(self, dt):
        while dt > 0:
            h = min(dt, 1 / 240)
            a = self.k * (self.target - self.v) - self.d * self.vel
            self.vel += a * h
            self.v += self.vel * h
            dt -= h

    def settled(self):
        return abs(self.target - self.v) < 0.2 and abs(self.vel) < 0.4

    def snap(self):
        self.v, self.vel = self.target, 0.0


# ── the island ───────────────────────────────────────────────────────────────────────────
class Island(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.Island")
        PAL.load()
        # what is going on
        self.title = ""
        self.active_addr = ""
        self.fullscreen = False
        self.media = None          # dict(status, player, title, artist, art, length)
        self.art = None            # GdkPixbuf
        self.art_rgb = None
        self.art_url = None
        self.position = 0.0
        self.position_at = 0.0
        self.osd = None            # dict(kind, value, muted, text, icon, until)
        self.note = None           # dict(app, summary, body, image, until)
        self.track_until = 0.0
        self.hover = False
        self.hover_since = 0.0
        self.left_at = 0.0
        # how it looks right now
        self.w, self.h = Spring(0), Spring(0)
        self.r = Spring(10, k=260, damping=26)
        self.fill = Spring(0.35, k=200, damping=28)    # background opacity
        self.scene = "hidden"
        self.prev_scene, self.scene_at = None, 0.0
        self.hits = []             # [(x, y, w, h, action)] from the last draw
        self.ticking = None
        self.slow = None
        self.last_frame = None
        self.timer = None
        self.pos_timer = None

    # ── setup
    def do_activate(self):
        prov = Gtk.CssProvider()
        prov.load_from_string("window.island, window.island > * { background: transparent; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("island")
        win.set_default_size(SURF_W, SURF_H)
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "island")
        LayerShell.set_layer(win, LayerShell.Layer.OVERLAY)    # above the bar
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        LayerShell.set_anchor(win, LayerShell.Edge.TOP, True)  # top centre
        LayerShell.set_exclusive_zone(win, -1)                 # sit in the bar, not under it
        LayerShell.set_margin(win, LayerShell.Edge.TOP, TOP)
        self.win = win

        area = Gtk.DrawingArea(content_width=SURF_W, content_height=SURF_H)
        area.set_draw_func(self.draw)
        area.set_cursor(Gdk.Cursor.new_from_name("pointer"))
        win.set_child(area)
        self.area = area

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self.on_hover(True))
        motion.connect("leave", lambda *_: self.on_hover(False))
        area.add_controller(motion)
        click = Gtk.GestureClick(button=0)
        click.connect("released", self.on_click)
        area.add_controller(click)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self.on_scroll)
        area.add_controller(scroll)

        win.connect("realize", lambda *_: self.set_input(0, 0, 0, 0))
        win.present()

        self.watch_colours()
        self.start_hyprland()
        self.start_media()
        self.start_osd_socket()
        self.start_notifications()
        self.update()

    def set_input(self, x, y, w, h):
        surf = self.win.get_surface()
        if surf is None:
            return
        if w < 1 or h < 1:
            surf.set_input_region(cairo.Region())
        else:
            surf.set_input_region(cairo.Region(cairo.RectangleInt(int(x), int(y), int(math.ceil(w)), int(math.ceil(h)))))

    def watch_colours(self):
        self.wal_mon = Gio.File.new_for_path(WAL).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.wal_mon.connect("changed", lambda *_: (PAL.load(), self.area.queue_draw()))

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

    # ── which scene, and its size
    def pick_scene(self):
        now = time.monotonic()
        if self.osd and self.osd["until"] > now:
            return "osd"
        if self.note and (self.note["until"] > now or self.note["hold"]):
            return "note"
        if self.media and self.hover and now - self.hover_since >= HOVER_DELAY:
            return "media"
        if self.media and self.track_until > now:
            return "track"
        if self.fullscreen or not (self.title or self.media):
            return "hidden"
        return "rest"

    def rest_parts(self):
        playing = self.media and self.media["status"] == "Playing"
        text = self.title or (self.media["title"] if self.media else "")
        if len(text) > 60:
            text = text[:59] + "…"
        return text, bool(playing)

    def scene_size(self, s):
        if s == "hidden":
            return 0, 0
        if s == "rest":
            text, flanks = self.rest_parts()
            tw = min(text_size(text, 13)[0], 460)
            return tw + 20 + (52 if flanks else 0), REST_H
        if s == "osd":
            if self.osd.get("kind") == "message":
                tw = text_size(self.osd.get("text", ""), 13, 600)[0]
                return min(tw + 66, 460), 36
            return 300, 36
        if s == "track":
            t = self.media
            tw = max(text_size(t["title"], 13, 600)[0], text_size(t["artist"], 11.5)[0])
            return min(max(tw + 92, 220), 440), 46
        if s == "media":
            return 420, 100
        if s == "note":
            lines = 0 if not self.note["body"] else layout(
                None, self.note["body"], 12.5, width=self.note_text_w(), lines=2).get_line_count()
            return 400, 62 + 16 * min(lines, 2)
        return 0, 0

    def note_text_w(self):
        return 400 - 14 - 40 - 12 - 16

    def update(self):
        """Re-evaluate what the island shows; animate towards it."""
        if self.note and self.note["until"] <= time.monotonic() and not self.note["hold"]:
            self.note = None
        s = self.pick_scene()
        if s != self.scene:
            self.prev_scene, self.scene, self.scene_at = self.scene, s, time.monotonic()
        w, h = self.scene_size(s)
        self.w.target, self.h.target = w, h
        self.r.target = 10 if s == "rest" else (h / 2 if h <= 46 else 22)
        self.fill.target = 0.35 if s == "rest" else 0.86
        if s == "hidden":
            self.r.target = min(10, self.r.v)
        self.start_ticking()
        # wake up again when the current transient ends
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        now = time.monotonic()
        ends = [t for t in (self.osd and self.osd["until"], self.note and self.note["until"],
                            self.track_until) if t and t > now]
        if self.hover and self.media and s != "media" and now - self.hover_since < HOVER_DELAY:
            ends.append(self.hover_since + HOVER_DELAY)
        if ends:
            self.timer = GLib.timeout_add(int((min(ends) - now) * 1000) + 15, self.on_timer)
        # keep the progress bar honest while the card is open
        if s == "media" and not self.pos_timer:
            self.pos_timer = GLib.timeout_add_seconds(2, self.poll_position)
        return False

    def on_timer(self):
        self.timer = None
        self.update()
        return False

    def poll_position(self):
        if self.scene != "media":
            self.pos_timer = None
            return False
        self.query_position()
        return True

    # ── animation loop (only while something moves)
    def start_ticking(self):
        if self.ticking is None:
            self.last_frame = None
            self.ticking = self.area.add_tick_callback(self.on_tick)

    def on_tick(self, widget, clock_):
        t = clock_.get_frame_time() / 1e6
        dt = 0 if self.last_frame is None else min(t - self.last_frame, 0.05)
        self.last_frame = t
        for sp in (self.w, self.h, self.r, self.fill):
            sp.step(dt)
        if self.h.v < 0:
            self.h.v = 0
        x = (SURF_W - self.w.v) / 2
        self.set_input(x - 2, 0, self.w.v + 4, self.h.v + 2)
        widget.queue_draw()
        moving = not all(sp.settled() for sp in (self.w, self.h, self.r, self.fill))
        fading = time.monotonic() - self.scene_at < 0.4
        if moving or fading:
            return True
        for sp in (self.w, self.h, self.r, self.fill):
            sp.snap()
        self.ticking = None
        widget.queue_draw()
        self.start_slow()
        return False

    def start_slow(self):
        """Between morphs only the music bars (and the progress bar) move: ~20 fps is plenty."""
        if self.slow is None and self.needs_slow():
            self.slow = GLib.timeout_add(50, self.on_slow)

    def needs_slow(self):
        bars = self.media and self.media["status"] == "Playing"
        return bool(bars and self.scene in ("rest", "track", "media"))

    def on_slow(self):
        if self.ticking is None and self.needs_slow():
            self.area.queue_draw()
            return True
        self.slow = None
        return False

    # ── input
    def on_hover(self, inside):
        now = time.monotonic()
        if inside:
            if not self.hover:
                self.hover, self.hover_since = True, now
            if self.note and self.scene == "note":
                self.note["hold"] = True
        else:
            self.left_at = now

            def leave():
                if self.left_at and time.monotonic() - self.left_at >= LEAVE_DELAY - 0.01:
                    self.hover, self.left_at = False, 0.0
                    if self.note and self.note["hold"]:
                        self.note["hold"] = False
                        self.note["until"] = max(self.note["until"], time.monotonic() + 1)
                    self.update()
                return False
            GLib.timeout_add(int(LEAVE_DELAY * 1000), leave)
        if inside:
            self.left_at = 0.0
        self.update()

    def on_click(self, gesture, n, x, y):
        button = gesture.get_current_button()
        for hx, hy, hw, hh, action in self.hits:
            if hx <= x <= hx + hw and hy <= y <= hy + hh:
                action(button)
                return
        if self.scene == "rest" and button == 1:
            run(f"{SCRIPTS}/window-menu.sh")

    def on_scroll(self, ctl, dx, dy):
        if self.scene in ("media", "track", "osd") or (self.scene == "rest" and self.media):
            run(f"{SCRIPTS}/osd.py", "volume", "-5" if dy > 0 else "+5")
        return True

    # ── drawing
    def draw(self, area, cr, width, height):
        self.hits = []
        w, h = self.w.v, self.h.v
        if w < 3 or h < 3:
            return
        x, y = (width - w) / 2, 0.5
        r = self.r.v
        rounded(cr, x, y, w, h, r)
        cr.set_source_rgba(*PAL.bg, self.fill.v)
        cr.fill_preserve()
        cr.set_source_rgba(*PAL.fg, 0.08 + 0.04 * (self.fill.v - 0.35) / 0.5)
        cr.set_line_width(1)
        cr.stroke_preserve()
        cr.clip()

        now = time.monotonic()
        k = now - self.scene_at
        out_a = max(0.0, 1 - k / 0.12)
        in_a = min(1.0, max(0.0, (k - 0.06) / 0.18))
        cx = width / 2
        if self.prev_scene and out_a > 0:
            self.draw_scene(cr, self.prev_scene, cx, out_a, hits=False)
        self.draw_scene(cr, self.scene, cx, in_a, hits=True)

    def draw_scene(self, cr, s, cx, a, hits):
        if a <= 0 or s == "hidden":
            return
        try:
            sw, sh = self.scene_size(s)
        except (TypeError, KeyError, AttributeError):
            return                                       # its data is gone (e.g. player closed)
        x0 = cx - sw / 2
        getattr(self, "draw_" + s)(cr, x0, 0.5, sw, sh, a, hits)

    def bars(self, cr, x, cy, a, scale=1.0):
        t = time.monotonic()
        rgb = self.art_rgb or PAL.accent
        playing = self.media and self.media["status"] == "Playing"
        for i, (f, ph) in enumerate(((6.1, 0.0), (8.3, 1.7), (5.2, 3.1), (7.4, 4.4))):
            v = 0.5 + 0.5 * math.sin(t * f + ph) * math.sin(t * f * 0.37 + ph * 2) if playing else 0.1
            bh = (3 + 10 * v) * scale
            rounded(cr, x + i * 4.5 * scale, cy - bh / 2, 2.6 * scale, bh, 1.3 * scale)
            cr.set_source_rgba(*rgb, a)
            cr.fill()

    def draw_rest(self, cr, x, y, w, h, a, hits):
        text, flanks = self.rest_parts()
        tx = x + 10 + (26 if flanks else 0)
        th = text_size(text, 13)[1]
        draw_text(cr, text, tx, y + (h - th) / 2, 13, (1, 1, 1), a, width=min(text_size(text, 13)[0], 460) + 1)
        if flanks:
            if self.art is not None:
                draw_image(cr, self.art, x + 6, y + 5, 18, 9, a)
            else:
                draw_text(cr, GLYPH["music"], x + 8, y + 5, 15, PAL.accent, a, family=ICON_FONT)
            self.bars(cr, x + w - 26, y + h / 2, a, 0.95)

    def draw_track(self, cr, x, y, w, h, a, hits):
        m = self.media
        if self.art is not None:
            draw_image(cr, self.art, x + 8, y + 8, 30, 8, a)
        else:
            draw_text(cr, GLYPH["music"], x + 12, y + 12, 20, PAL.accent, a, family=ICON_FONT)
        tw = w - 50 - 34
        draw_text(cr, m["title"], x + 48, y + 6, 13, PAL.fg, a, weight=600, width=tw)
        draw_text(cr, m["artist"], x + 48, y + 24, 11.5, PAL.fg, a * 0.6, width=tw)
        self.bars(cr, x + w - 28, y + h / 2, a, 1.1)

    def draw_media(self, cr, x, y, w, h, a, hits):
        m = self.media
        pad, art = 14, 72
        if self.art is not None:
            draw_image(cr, self.art, x + pad, y + pad, art, 14, a)
        else:
            rounded(cr, x + pad, y + pad, art, art, 14)
            cr.set_source_rgba(*PAL.fg, 0.08 * a)
            cr.fill()
            draw_text(cr, GLYPH["music"], x + pad + art / 2, y + pad + 20, 30, PAL.accent, a,
                      family=ICON_FONT, align="center")
        tx = x + pad + art + 14
        tw = x + w - pad - tx
        draw_text(cr, m["title"], tx, y + 13, 14.5, PAL.fg, a, weight=600, width=tw - 22)
        draw_text(cr, m["artist"] or m["player"], tx, y + 33, 12, PAL.fg, a * 0.62, width=tw - 22)
        self.bars(cr, x + w - pad - 15, y + 23, a, 0.85)
        # progress
        length, pos = m["length"], self.media_position()
        py = y + 58
        rounded(cr, tx, py, tw, 4, 2)
        cr.set_source_rgba(*PAL.fg, 0.14 * a)
        cr.fill()
        if length:
            rounded(cr, tx, py, max(4, tw * min(pos / length, 1)), 4, 2)
            cr.set_source_rgba(*(self.art_rgb or PAL.accent), a)
            cr.fill()
            draw_text(cr, clock(pos), tx, py + 10, 10.5, PAL.fg, a * 0.5)
            draw_text(cr, clock(length), tx + tw, py + 10, 10.5, PAL.fg, a * 0.5, align="right")
        # controls
        mid = tx + tw / 2
        play = GLYPH["pause"] if m["status"] == "Playing" else GLYPH["play"]
        for dx, glyph, size, cmd in ((-34, GLYPH["prev"], 17, "previous"), (0, play, 21, "play-pause"),
                                     (34, GLYPH["next"], 17, "next")):
            gw, gh = text_size(glyph, size, family=ICON_FONT)
            gx, gy = mid + dx - gw / 2, py + 21 - gh / 2
            draw_text(cr, glyph, gx, gy, size, PAL.fg, a * (1 if dx == 0 else 0.8), family=ICON_FONT)
            if hits:
                self.hits.append((gx - 8, gy - 4, gw + 16, gh + 8,
                                  lambda b, c=cmd: b == 1 and run("playerctl", c)))

    def draw_osd(self, cr, x, y, w, h, a, hits):
        o = self.osd
        if o.get("kind") == "message":
            icon = ICON_NAMES.get(o.get("icon", ""), o.get("icon") if len(o.get("icon", "")) == 1 else "󰋽")
            draw_text(cr, icon, x + 16, y + (h - 18) / 2, 16, PAL.accent, a, family=ICON_FONT)
            th = text_size(o.get("text", ""), 13, 600)[1]
            draw_text(cr, o.get("text", ""), x + 44, y + (h - th) / 2, 13, PAL.fg, a, weight=600, width=w - 60)
            return
        v = max(0, min(int(o.get("value", 0)), 100))
        muted = o.get("muted")
        if o.get("kind") == "brightness":
            icon = GLYPH["brightness"]
        else:
            icon = GLYPH["volume-mute"] if muted or v == 0 else GLYPH["volume-low"] if v < 40 else GLYPH["volume"]
        draw_text(cr, icon, x + 16, y + (h - 18) / 2, 16, PAL.fg, a * (0.5 if muted else 1), family=ICON_FONT)
        bx, bw = x + 46, w - 46 - 50
        rounded(cr, bx, y + h / 2 - 3, bw, 6, 3)
        cr.set_source_rgba(*PAL.fg, 0.14 * a)
        cr.fill()
        if v:
            rounded(cr, bx, y + h / 2 - 3, max(6, bw * v / 100), 6, 3)
            cr.set_source_rgba(*(PAL.fg if muted else PAL.accent), a * (0.35 if muted else 1))
            cr.fill()
        label = "Muted" if muted else str(v)
        th = text_size(label, 12.5, 600)[1]
        draw_text(cr, label, x + w - 16, y + (h - th) / 2, 12.5, PAL.fg, a * 0.85, weight=600, align="right")

    def draw_note(self, cr, x, y, w, h, a, hits):
        n = self.note
        pad, size = 14, 40
        iy = y + 12
        if n.get("pic") is not None:
            draw_image(cr, n["pic"], x + pad, iy, size, 10, a)
        else:
            rounded(cr, x + pad, iy, size, size, 10)
            cr.set_source_rgba(*PAL.accent, 0.2 * a)
            cr.fill()
            draw_text(cr, GLYPH["bell"], x + pad + size / 2, iy + 9, 19, PAL.accent, a, family=ICON_FONT, align="center")
        tx, tw = x + pad + size + 12, self.note_text_w()
        draw_text(cr, n["app"] or "Notification", tx, y + 9, 11, PAL.fg, a * 0.5, width=tw)
        draw_text(cr, n["summary"], tx, y + 24, 13.5, PAL.fg, a, weight=600, width=tw)
        if n["body"]:
            lay = layout(cr, n["body"], 12.5, width=tw, lines=2)
            cr.set_source_rgba(*PAL.fg, a * 0.75)
            cr.move_to(tx, y + 43)
            PangoCairo.show_layout(cr, lay)
        if hits:
            def act(b):
                if b == 1:
                    run("swaync-client", "-t", "-sw")
                self.note = None
                self.update()
            self.hits.append((x, y, w, h, act))


def run(*cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


if __name__ == "__main__":
    app = Island()
    try:
        app.run([])
    finally:
        try:
            os.unlink(SOCK)
        except OSError:
            pass
