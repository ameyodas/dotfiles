"""The window: the layer-shell card with the full and minimised (pill) layouts, hover buttons,
dragging, the lock, and the once-a-second refresh that feeds the numbers to the drawing."""
import json
import os
import signal
import socket
import subprocess

from gi.repository import Gdk, GLib, GLibUnix, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

import settings
from settings import (C_CPU, C_GPU, C_MEM, CSS, DESK, I_LOCK, I_MAX, I_MIN, I_UNLOCK,
                      PAD, WIDTH)
from drawing import Graph, Rings, dot
from stats import Sensors, hm, human_rate, human_size, level_color, read, uptime
from theme_css import Theme


def label(text="", css=None, xalign=0.0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in (css or "").split():
        lab.add_css_class(c)
    return lab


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
        self.state = settings.load_state()
        self.drag_from = None

    # ── persistence / placement
    def save(self):
        settings.save_state(self.state)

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
        # the shared look (~/.cache/theme/gtk4.css) with this widget's own CSS on top
        self.theme = Theme(CSS)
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
        items = [("net", ""), ("disk", "")]
        if self.sensors.battery:
            items.append(("bat", ""))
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
        subprocess.Popen([DESK, "system-monitor"], start_new_session=True)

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
                icons = ""
                ic.set_text("" if status == "Charging" else icons[min(10, cap // 10)])
                v.set_text(f"{cap}%")
                if eta and status == "Discharging":
                    sub.set_text(f"{hm(eta)} left")
                elif eta and status == "Charging":
                    sub.set_text(f"full in {hm(eta)}")
                else:
                    sub.set_text({"Charging": "charging", "Full": "full",
                                  "Not charging": "plugged in"}.get(status, ""))
        return True
