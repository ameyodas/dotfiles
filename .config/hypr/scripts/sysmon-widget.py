#!/usr/bin/env python3
"""System usage widget on the desktop (behind windows, top-right under the bar).

Concentric rings for CPU / memory / GPU with the CPU temperature in the middle, a list of the
same values beside them, a one-minute CPU graph, and network / disk / battery underneath.
Frosted glass like the rest of the desktop (Hyprland blur on layer namespace "sysmon").
Rings turn amber / red when something runs hot.

Hover it for two small buttons: minimize (compact pill with mini rings) and lock. Unlocked,
drag it anywhere; position, lock and minimized state are kept in ~/.local/state/sysmon-widget.json.
Runs as sysmon-widget.service.  Super+Shift+W shows/hides it (SIGUSR1).
Click it to open btop.  Everything is read from /proc and /sys once a second.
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

import math
import json
import signal
import socket
import subprocess
import time
from collections import deque

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("GLibUnix", "2.0")
import cairo  # noqa: E402  (python-cairo: lets GTK hand Python a drawing context)
from gi.repository import Gdk, GLib, GLibUnix, Gtk, Pango, PangoCairo  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

HOME = os.path.expanduser("~")
DISKS = [("/", "System"), ("/mnt/data", "Data")]      # mount point, label (missing ones are skipped)
HISTORY = 60                                          # seconds of CPU graph
WARN, HOT = 75, 90                                    # % (and °C for temperature)
AMBER, RED = (0.98, 0.72, 0.36), (0.97, 0.42, 0.47)
# ring colours: clear, distinct hues that read well on dark glass (hot values override them)
C_CPU, C_MEM, C_GPU = (0.42, 0.83, 0.98), (0.69, 0.60, 0.99), (0.48, 0.89, 0.71)
WIDTH, PAD = 336, 20
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "sysmon-widget.json")
I_LOCK, I_UNLOCK, I_MIN, I_MAX = "\U000F033E", "\U000F0FC6", "\U000F0615", "\U000F0616"

CSS = """
window.sysmon, window.sysmon.background {
  background: none;
  background-color: transparent;
  box-shadow: none;
  border: none;
}
.card {
  background-color: rgba(14, 14, 18, 0.34);
  background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.015) 55%);
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 26px;
  color: #ffffff;
  font-family: "SF Pro Text";
}
.metric-name { color: rgba(255, 255, 255, 0.62); font-size: 12px; font-weight: 500; }
.metric-value { font-family: "SF Pro Display"; font-size: 17px; font-weight: 700; font-feature-settings: "tnum"; }
.metric-unit { color: rgba(255, 255, 255, 0.45); font-size: 11px; font-weight: 600; }
.caption { color: rgba(255, 255, 255, 0.42); font-size: 10.5px; font-weight: 600; letter-spacing: 0.4px; font-feature-settings: "tnum"; }
.foot-value { font-size: 12.5px; font-weight: 600; font-feature-settings: "tnum"; }
.foot-sub { color: rgba(255, 255, 255, 0.45); font-size: 10.5px; font-feature-settings: "tnum"; }
.foot-icon { font-family: "JetBrainsMono Nerd Font Mono"; font-size: 13px; color: rgba(255, 255, 255, 0.55); }
.card.mini { border-radius: 999px; }
.card.unlocked { border-color: rgba(255, 255, 255, 0.30); }
.mini-name { color: rgba(255, 255, 255, 0.55); font-size: 10.5px; font-weight: 600; }
.mini-value { font-size: 12.5px; font-weight: 700; font-feature-settings: "tnum"; }
.mini-values { transition: opacity 160ms ease; }
.card.hover .mini-values { opacity: 0.18; }
/* hover controls: invisible until the pointer is over the card */
button.ctl {
  min-width: 24px; min-height: 24px; padding: 0;
  border-radius: 999px; border: none; box-shadow: none; outline: none;
  background: rgba(255, 255, 255, 0.10);
  color: rgba(255, 255, 255, 0.80);
  font-family: "JetBrainsMono Nerd Font Mono"; font-size: 12px;
  opacity: 0;
  transition: opacity 160ms ease, background 120ms ease;
}
.card.hover button.ctl { opacity: 1; }
button.ctl:hover { background: rgba(255, 255, 255, 0.20); color: #ffffff; }
button.ctl.active { background: rgba(255, 255, 255, 0.22); color: #ffffff; }
.hairline { background-color: rgba(255, 255, 255, 0.09); min-height: 1px; }
"""


# ── readers ──────────────────────────────────────────────────────────────────

def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


class Sensors:
    def __init__(self):
        self.prev_cpu = self._cpu_times()
        self.prev_net = None
        self.iface = None
        self.hwmon_temp = self._find_temp()
        self.gpu_temp_path = next((f"/sys/class/hwmon/{h}/temp1_input" for h in sorted(os.listdir("/sys/class/hwmon"))
                                   if read(f"/sys/class/hwmon/{h}/name") in ("amdgpu", "nouveau", "i915", "xe")), None)
        self.gpu_busy = next((f"/sys/class/drm/{c}/device/gpu_busy_percent"
                              for c in sorted(os.listdir("/sys/class/drm"))
                              if os.path.exists(f"/sys/class/drm/{c}/device/gpu_busy_percent")), None)
        self.battery = next((f"/sys/class/power_supply/{b}" for b in sorted(os.listdir("/sys/class/power_supply"))
                             if read(f"/sys/class/power_supply/{b}/type") == "Battery"
                             and read(f"/sys/class/power_supply/{b}/scope") != "Device"), None)

    @staticmethod
    def _cpu_times():
        f = read("/proc/stat").split("\n", 1)[0].split()[1:9]
        v = list(map(int, f))
        return sum(v), v[3] + v[4]

    @staticmethod
    def _find_temp():
        for h in sorted(os.listdir("/sys/class/hwmon")):
            if read(f"/sys/class/hwmon/{h}/name") in ("k10temp", "coretemp", "zenpower"):
                return f"/sys/class/hwmon/{h}/temp1_input"
        return "/sys/class/thermal/thermal_zone0/temp"

    def cpu(self):
        total, idle = self._cpu_times()
        pt, pi = self.prev_cpu
        self.prev_cpu = (total, idle)
        dt = total - pt
        return 0.0 if dt <= 0 else 100.0 * (dt - (idle - pi)) / dt

    @staticmethod
    def memory():
        m = {}
        for line in read("/proc/meminfo").splitlines():
            k, v = line.split(":", 1)
            m[k] = int(v.split()[0])
        total, avail = m["MemTotal"], m["MemAvailable"]
        return 100.0 * (total - avail) / total, (total - avail) / 1048576, total / 1048576

    def gpu(self):
        return float(read(self.gpu_busy, "0") or 0) if self.gpu_busy else None

    def gpu_temp(self):
        return int(read(self.gpu_temp_path, "0") or 0) / 1000 if self.gpu_temp_path else None

    def temp(self):
        return int(read(self.hwmon_temp, "0") or 0) / 1000

    def _default_iface(self):
        for line in read("/proc/net/route").splitlines()[1:]:
            parts = line.split()
            if len(parts) > 2 and parts[1] == "00000000":
                return parts[0]
        return None

    def network(self):
        iface = self._default_iface()
        if iface != self.iface:
            self.iface, self.prev_net = iface, None
        if not iface:
            return None, 0, 0
        now = time.monotonic()
        rx = int(read(f"/sys/class/net/{iface}/statistics/rx_bytes", "0"))
        tx = int(read(f"/sys/class/net/{iface}/statistics/tx_bytes", "0"))
        down = up = 0.0
        if self.prev_net:
            t, prx, ptx = self.prev_net
            dt = max(now - t, 1e-3)
            down, up = (rx - prx) / dt, (tx - ptx) / dt
        self.prev_net = (now, rx, tx)
        return iface, down, up

    @staticmethod
    def disks():
        out = []
        for mount, label in DISKS:
            if not os.path.ismount(mount):
                continue
            st = os.statvfs(mount)
            total = st.f_blocks * st.f_frsize
            used = total - st.f_bavail * st.f_frsize
            out.append((label, used, total))
        return out

    def battery_state(self):
        if not self.battery:
            return None
        cap = int(read(f"{self.battery}/capacity", "0") or 0)
        status = read(f"{self.battery}/status", "Unknown")
        power = int(read(f"{self.battery}/power_now", "0") or 0)
        energy = int(read(f"{self.battery}/energy_now", "0") or 0)
        full = int(read(f"{self.battery}/energy_full", "0") or 0)
        if not power:   # some batteries report charge (µAh) and current (µA) instead of energy and power
            power = int(read(f"{self.battery}/current_now", "0") or 0)
            energy = int(read(f"{self.battery}/charge_now", "0") or 0)
            full = int(read(f"{self.battery}/charge_full", "0") or 0)
        eta = None
        if power > 0:
            hours = energy / power if status == "Discharging" else (full - energy) / power if status == "Charging" else None
            if hours is not None and 0 < hours < 48:
                eta = hours
        return cap, status, eta


# ── formatting ───────────────────────────────────────────────────────────────

def human_rate(b):
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if b < 1000 or unit == "GB/s":
            return f"{b:.0f} {unit}" if unit in ("B/s", "KB/s") else f"{b:.1f} {unit}"
        b /= 1000


def human_size(b):
    g = b / 1e9
    return f"{g / 1000:.1f} TB" if g >= 1000 else f"{g:.0f} GB"


def hm(hours):
    h, m = int(hours), int(round((hours - int(hours)) * 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h}h {m:02d}m" if h else f"{m}m"


def uptime():
    s = float(read("/proc/uptime", "0").split()[0])
    d, rem = divmod(int(s), 86400)
    h, m = rem // 3600, (rem % 3600) // 60
    return f"up {d}d {h}h" if d else f"up {h}h {m:02d}m"


def level_color(value, accent, warn=WARN, hot=HOT):
    if value >= hot:
        return RED
    if value >= warn:
        return AMBER
    return accent


# ── drawing widgets ──────────────────────────────────────────────────────────

def pango_text(cr, text, font, rgba, cx, cy):
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(Pango.FontDescription.from_string(font))
    attrs = Pango.AttrList()
    attrs.insert(Pango.attr_font_features_new("tnum"))
    layout.set_attributes(attrs)
    layout.set_text(text, -1)
    tw, th = layout.get_pixel_size()
    cr.set_source_rgba(*rgba)
    cr.move_to(cx - tw / 2, cy - th / 2)
    PangoCairo.show_layout(cr, layout)


class Rings(Gtk.DrawingArea):
    """Three concentric activity rings (outer CPU, middle memory, inner GPU), temperature inside."""
    def __init__(self, app, size=124, lw=9, gap=3, text=True):
        super().__init__(content_width=size, content_height=size, valign=Gtk.Align.CENTER)
        self.app, self.SIZE, self.LW, self.GAP, self.text = app, size, lw, gap, text
        self.target = [0.0, 0.0, 0.0]
        self.shown = [0.0, 0.0, 0.0]
        self.colors = [C_CPU, C_MEM, C_GPU]
        self.temp, self.temp_color = "", (1, 1, 1)
        self.set_draw_func(self.draw)

    def set(self, values, colors, temp, temp_color):
        self.target = [max(0.0, min(100.0, v)) for v in values]
        self.colors, self.temp, self.temp_color = colors, temp, temp_color
        self.app.animate()

    def step(self):
        moving = False
        for i, (t, v) in enumerate(zip(self.target, self.shown)):
            d = t - v
            self.shown[i] = t if abs(d) < 0.2 else v + d * 0.22
            moving |= self.shown[i] != t
        self.queue_draw()
        return moving

    def draw(self, _a, cr, w, h):
        cx, cy = w / 2, h / 2
        start = -math.pi / 2
        cr.set_line_cap(1)
        for i in range(3):
            r = min(w, h) / 2 - self.LW / 2 - 1 - i * (self.LW + self.GAP)
            col = self.colors[i]
            cr.set_line_width(self.LW)
            cr.set_source_rgba(*col, 0.16)                       # track in the ring's own hue
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.stroke()
            frac = self.shown[i] / 100
            if frac > 0.004:
                end = start + 2 * math.pi * max(frac, 0.012)
                cr.set_source_rgba(*col, 1.0)
                cr.arc(cx, cy, r, start, end)
                cr.stroke()
        if self.text:
            pango_text(cr, self.temp, "SF Pro Display Bold 13", (*self.temp_color, 0.95), cx, cy - 4)
            pango_text(cr, "CPU", "SF Pro Text Semibold 7", (1, 1, 1, 0.45), cx, cy + 11)


class Graph(Gtk.DrawingArea):
    def __init__(self, app):
        super().__init__(content_width=WIDTH - 2 * PAD, content_height=40)
        self.app = app
        self.data = deque([0.0] * HISTORY, maxlen=HISTORY)
        self.set_draw_func(self.draw)

    def push(self, v):
        self.data.append(v)
        self.queue_draw()

    def draw(self, _a, cr, w, h):
        pts = list(self.data)
        n = len(pts)
        step = w / (n - 1)
        scale = min(100.0, max(20.0, max(pts) * 1.25))
        y = lambda v: h - 2 - (h - 6) * min(v, scale) / scale  # noqa: E731

        def path():
            cr.move_to(0, y(pts[0]))
            for i in range(1, n):
                x0, x1 = (i - 1) * step, i * step
                xm = (x0 + x1) / 2
                cr.curve_to(xm, y(pts[i - 1]), xm, y(pts[i]), x1, y(pts[i]))
        col = self.app.cpu_color
        grad = cairo.LinearGradient(0, 0, 0, h)
        grad.add_color_stop_rgba(0, *col, 0.30)
        grad.add_color_stop_rgba(1, *col, 0.0)
        path()
        cr.line_to(w, h)
        cr.line_to(0, h)
        cr.close_path()
        cr.set_source(grad)
        cr.fill()
        # line fades in from the left (older samples quieter)
        lg = cairo.LinearGradient(0, 0, w, 0)
        lg.add_color_stop_rgba(0, *col, 0.25)
        lg.add_color_stop_rgba(1, *col, 1.0)
        path()
        cr.set_source(lg)
        cr.set_line_width(1.8)
        cr.stroke()
        cr.set_source_rgba(*col, 1.0)
        cr.arc(w - 2, y(pts[-1]), 2.6, 0, 2 * math.pi)
        cr.fill()


# ── window ───────────────────────────────────────────────────────────────────

def label(text="", css=None, xalign=0.0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in (css or "").split():
        lab.add_css_class(c)
    return lab


def dot(rgb):
    area = Gtk.DrawingArea(content_width=8, content_height=8, valign=Gtk.Align.CENTER)

    def draw(_a, cr, w, h):
        cr.set_source_rgba(*area.rgb, 1)
        cr.arc(w / 2, h / 2, 4, 0, 2 * math.pi)
        cr.fill()
    area.rgb = rgb
    area.set_draw_func(draw)
    return area


def hypr_cursor():
    """Pointer position in global coordinates, straight from Hyprland's socket (fast)."""
    sock = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hypr",
                        os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""), ".socket.sock")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(0.2)
            c.connect(sock)
            c.sendall(b"j/cursorpos")
            data = b""
            while chunk := c.recv(4096):
                data += chunk
        pos = json.loads(data)
        return pos["x"], pos["y"]
    except (OSError, ValueError, KeyError):
        return None


def ctl_button(icon, tip, cb):
    b = Gtk.Button(label=icon, tooltip_text=tip, valign=Gtk.Align.CENTER)
    b.add_css_class("ctl")
    b.set_cursor(Gdk.Cursor.new_from_name("pointer"))
    b.connect("clicked", lambda *_: cb())
    return b


class Widget(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.ameyo.SysmonWidget")
        self.sensors = Sensors()
        self.cpu_color = C_CPU
        self.animating = False
        self.state = {"x": None, "y": 14, "locked": True, "mini": False}
        try:
            with open(STATE) as f:
                self.state.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.drag_from = None

    # ── persistence / placement
    def save(self):
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w") as f:
            json.dump(self.state, f)

    def monitor_size(self):
        mons = Gdk.Display.get_default().get_monitors()
        g = mons.get_item(0).get_geometry() if mons.get_n_items() else None
        return (g.width, g.height) if g else (1920, 1080)

    def place(self):
        mw, mh = self.monitor_size()
        w = self.frame.get_width() or (WIDTH if not self.state["mini"] else 200)
        h = self.frame.get_height() or 100
        if self.state["x"] is None:                       # first run: top-right, under the bar
            self.state["x"] = mw - WIDTH - 14
        self.state["x"] = int(max(0, min(self.state["x"], mw - w)))
        self.state["y"] = int(max(0, min(self.state["y"], mh - h - 40)))
        LayerShell.set_margin(self.win, LayerShell.Edge.LEFT, self.state["x"])
        LayerShell.set_margin(self.win, LayerShell.Edge.TOP, self.state["y"])

    # ── build
    def do_activate(self):
        prov = Gtk.CssProvider()
        prov.load_from_string(CSS)
        # above USER priority: ~/.config/gtk-4.0/gtk.css is the whole Breeze theme, and at the
        # normal app priority its window background would paint the corners around the card
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("sysmon")
        LayerShell.init_for_window(win)
        LayerShell.set_namespace(win, "sysmon")
        LayerShell.set_layer(win, LayerShell.Layer.BOTTOM)          # under windows, over the wallpaper
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        LayerShell.set_anchor(win, LayerShell.Edge.TOP, True)
        LayerShell.set_anchor(win, LayerShell.Edge.LEFT, True)       # position = left/top margins
        self.win = win

        self.frame = Gtk.Box()
        self.frame.add_css_class("card")
        win.set_child(self.frame)
        self.stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False, interpolate_size=False,
                               transition_type=Gtk.StackTransitionType.NONE)
        self.frame.append(self.stack)
        self.stack.add_named(self.build_full(), "full")
        self.stack.add_named(self.build_mini(), "mini")

        # hover shows the controls
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self.frame.add_css_class("hover"))
        motion.connect("leave", lambda *_: self.frame.remove_css_class("hover"))
        self.frame.add_controller(motion)
        # drag to move (only while unlocked)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.on_drag_begin)
        drag.connect("drag-update", self.on_drag_update)
        drag.connect("drag-end", self.on_drag_end)
        self.frame.add_controller(drag)
        # plain click opens btop
        click = Gtk.GestureClick()
        click.connect("released", self.on_click)
        self.frame.add_controller(click)

        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, lambda: (self.toggle_mini(), True)[1])
        self.apply_mode()
        self.apply_lock()
        self.tick()
        GLib.timeout_add_seconds(1, self.tick)
        win.present()
        GLib.idle_add(lambda: (self.place(), False)[1])

    def controls(self):
        box = Gtk.Box(spacing=6, valign=Gtk.Align.START)
        mini = ctl_button(I_MIN if not self.state["mini"] else I_MAX, "Minimize", self.toggle_mini)
        lock = ctl_button(I_LOCK, "Lock position", self.toggle_lock)
        box.append(mini)
        box.append(lock)
        self.lock_buttons.append(lock)
        self.mini_buttons.append(mini)
        return box

    def build_full(self):
        self.lock_buttons, self.mini_buttons = [], []
        overlay = Gtk.Overlay(width_request=WIDTH)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, hexpand=True,
                       margin_start=PAD, margin_end=PAD, margin_top=PAD + 6, margin_bottom=PAD - 2)
        overlay.set_child(card)
        ctl = self.controls()
        ctl.set_halign(Gtk.Align.END)
        ctl.set_margin_top(10)
        ctl.set_margin_end(12)
        overlay.add_overlay(ctl)

        # ── rings + values
        top = Gtk.Box(spacing=22)
        self.rings = Rings(self)
        top.append(self.rings)
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True, valign=Gtk.Align.CENTER)
        self.vals, self.dots, self.subs = {}, {}, {}
        for key, name, col in (("cpu", "CPU", C_CPU), ("mem", "Memory", C_MEM), ("gpu", "GPU", C_GPU)):
            row = Gtk.Box(spacing=9)
            d = dot(col)
            row.append(d)
            col_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
            col_box.append(label(name, "metric-name"))
            sub = label("", "caption")
            col_box.append(sub)
            row.append(col_box)
            val = label("", "metric-value", xalign=1.0)
            row.append(val)
            lst.append(row)
            self.vals[key], self.dots[key], self.subs[key] = val, d, sub
        top.append(lst)
        card.append(top)

        # ── graph
        g = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        gh = Gtk.Box()
        gh.append(label("CPU usage · past 60 s", "caption", hexpand=True))
        self.load = label("", "caption", xalign=1.0)
        gh.append(self.load)
        g.append(gh)
        self.graph = Graph(self)
        g.append(self.graph)
        card.append(g)

        line = Gtk.Box()
        line.add_css_class("hairline")
        card.append(line)

        # ── footer: network · disk · battery
        foot = Gtk.Box(homogeneous=True, spacing=8)
        self.foot = {}
        items = [("net", "󰖩"), ("disk", "󰋊")]
        if self.sensors.battery:
            items.append(("bat", "󰁹"))
        for key, icon in items:
            cell = Gtk.Box(spacing=8)
            ic = label(icon, "foot-icon", valign=Gtk.Align.START)
            cell.append(ic)
            txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            v, sub = label("", "foot-value"), label("", "foot-sub")
            txt.append(v)
            txt.append(sub)
            cell.append(txt)
            foot.append(cell)
            self.foot[key] = (ic, v, sub)
        card.append(foot)
        return overlay

    def build_mini(self):
        overlay = Gtk.Overlay()
        row = Gtk.Box(spacing=14, margin_start=9, margin_end=18, margin_top=8, margin_bottom=8)
        overlay.set_child(row)
        self.mini_rings = Rings(self, size=40, lw=4, gap=1.5, text=False)
        row.append(self.mini_rings)
        vals = Gtk.Box(spacing=14, valign=Gtk.Align.CENTER)
        vals.add_css_class("mini-values")
        self.mini_vals = {}
        for key, name in (("cpu", "CPU"), ("mem", "MEM"), ("tmp", "TEMP")):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            col.append(label(name, "mini-name"))
            v = label("", "mini-value")
            col.append(v)
            vals.append(col)
            self.mini_vals[key] = v
        row.append(vals)
        # controls float over the values on hover, so the pill keeps no empty space for them
        ctl = self.controls()
        ctl.set_halign(Gtk.Align.END)
        ctl.set_valign(Gtk.Align.CENTER)
        ctl.set_margin_end(12)
        overlay.add_overlay(ctl)
        return overlay

    # ── modes
    def apply_mode(self):
        mini = self.state["mini"]
        self.stack.set_visible_child_name("mini" if mini else "full")
        self.frame.remove_css_class("mini") if not mini else self.frame.add_css_class("mini")
        for b in self.mini_buttons:
            b.set_label(I_MAX if mini else I_MIN)
            b.set_tooltip_text("Expand" if mini else "Minimize")

    def apply_lock(self):
        locked = self.state["locked"]
        for b in self.lock_buttons:
            b.set_label(I_LOCK if locked else I_UNLOCK)
            b.set_tooltip_text("Unlock to move" if locked else "Lock position")
            (b.remove_css_class if locked else b.add_css_class)("active")
        (self.frame.remove_css_class if locked else self.frame.add_css_class)("unlocked")
        self.frame.set_cursor(None if locked else Gdk.Cursor.new_from_name("grab"))

    def toggle_mini(self):
        self.old_w = self.win.get_width()
        self.state["mini"] = not self.state["mini"]
        self.apply_mode()
        self.fit()

    def fit(self):
        """Shrink/grow the layer surface to the new content. A GTK window never gives back
        size on its own, so ask for the smallest size and let the content push it out."""
        self.win.set_default_size(1, 1)
        self.frame.queue_resize()
        GLib.idle_add(self._fit_check)

    def _fit_check(self):
        nat = self.frame.get_preferred_size()[1]
        if self.win.get_width() > nat.width + 2 or self.win.get_height() > nat.height + 2:
            # still the old size: remap the surface, which always takes the natural size
            self.win.set_visible(False)
            self.win.set_visible(True)
        # on the right half of the screen, keep the right edge where it was (it grows/shrinks leftward)
        new_w = nat.width
        old_w = getattr(self, "old_w", None)
        if old_w and self.state["x"] + old_w / 2 > self.monitor_size()[0] / 2:
            self.state["x"] += old_w - new_w
        self.old_w = None
        self.place()
        self.save()
        return False

    def toggle_lock(self):
        self.state["locked"] = not self.state["locked"]
        self.apply_lock()
        self.save()

    def toggle(self):
        self.win.set_visible(not self.win.get_visible())
        return True

    # ── drag
    def on_drag_begin(self, gesture, _x, _y):
        if self.state["locked"]:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        pos = hypr_cursor()
        self.drag_from = (pos, self.state["x"], self.state["y"]) if pos else None
        self.moved = False

    def on_drag_update(self, gesture, ox, oy):
        if not self.drag_from or abs(ox) + abs(oy) < 3 and not self.moved:
            return
        pos = hypr_cursor()
        if not pos:
            return
        (px, py), x0, y0 = self.drag_from
        self.moved = True
        self.frame.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
        self.state["x"], self.state["y"] = x0 + pos[0] - px, y0 + pos[1] - py
        self.place()

    def on_drag_end(self, *_):
        if self.drag_from and self.moved:
            self.save()
            self.frame.set_cursor(Gdk.Cursor.new_from_name("grab"))
        self.drag_from = None

    def on_click(self, gesture, n, x, y):
        if getattr(self, "moved", False):
            self.moved = False
            return
        picked = self.frame.pick(x, y, Gtk.PickFlags.DEFAULT)
        while picked is not None:                     # clicks on the buttons aren't "open btop"
            if isinstance(picked, Gtk.Button):
                return
            picked = picked.get_parent()
        subprocess.Popen([f"{HOME}/.config/hypr/scripts/btop-dropdown.sh"], start_new_session=True)

    # ── animation + data
    def animate(self):
        if not self.animating:
            self.animating = True
            GLib.timeout_add(16, self._frame)

    def _frame(self):
        a = self.rings.step()
        b = self.mini_rings.step()
        self.animating = a or b
        return self.animating

    def tick(self):
        s = self.sensors
        cpu = s.cpu()
        mem, used_g, total_g = s.memory()
        gpu = s.gpu()
        temp = s.temp()
        c_cpu, c_mem = level_color(cpu, C_CPU), level_color(mem, C_MEM)
        c_gpu = level_color(gpu or 0, C_GPU)
        c_tmp = level_color(temp, (1, 1, 1), 75, 88)
        self.cpu_color = c_cpu
        for r in (self.rings, self.mini_rings):
            r.set([cpu, mem, gpu or 0], [c_cpu, c_mem, c_gpu], f"{temp:.0f}°", c_tmp)
        self.mini_vals["cpu"].set_text(f"{cpu:.0f}%")
        self.mini_vals["mem"].set_text(f"{mem:.0f}%")
        self.mini_vals["tmp"].set_text(f"{temp:.0f}°")
        self.vals["cpu"].set_text(f"{cpu:.0f}%")
        self.vals["mem"].set_text(f"{mem:.0f}%")
        self.vals["gpu"].set_text(f"{gpu:.0f}%" if gpu is not None else "–")
        la = read("/proc/loadavg").split()
        self.subs["cpu"].set_text(f"load {la[0]}" if la else "")
        self.subs["mem"].set_text(f"{used_g:.1f} of {total_g:.0f} GB")
        gt = s.gpu_temp()
        self.subs["gpu"].set_text(f"{gt:.0f}°C" if gt else "")
        for key, col in (("cpu", c_cpu), ("mem", c_mem), ("gpu", c_gpu)):
            self.dots[key].rgb = col
            self.dots[key].queue_draw()
        self.graph.push(cpu)
        self.load.set_text(uptime())

        iface, down, up = s.network()
        _, v, sub = self.foot["net"]
        if iface:
            v.set_text(f"↓ {human_rate(down)}")
            sub.set_text(f"↑ {human_rate(up)}")
        else:
            v.set_text("Offline")
            sub.set_text("")

        _, v, sub = self.foot["disk"]
        disks = s.disks()
        if disks:
            lab, used, total = disks[0]
            v.set_text(f"{used / total * 100:.0f}% used")
            sub.set_text(f"{human_size(total - used)} free")

        if "bat" in self.foot:
            b = s.battery_state()
            ic, v, sub = self.foot["bat"]
            if b:
                cap, status, eta = b
                icons = "󰂎󰁺󰁻󰁼󰁽󰁾󰁿󰂀󰂁󰂂󰁹"
                ic.set_text("󰂄" if status == "Charging" else icons[min(10, cap // 10)])
                v.set_text(f"{cap}%")
                if eta and status == "Discharging":
                    sub.set_text(f"{hm(eta)} left")
                elif eta and status == "Charging":
                    sub.set_text(f"full in {hm(eta)}")
                else:
                    sub.set_text({"Charging": "charging", "Full": "full",
                                  "Not charging": "plugged in"}.get(status, ""))
        return True


if __name__ == "__main__":
    sys.exit(Widget().run([]))
