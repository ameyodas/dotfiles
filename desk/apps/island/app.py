"""The island itself: the layer-shell window, which scene is showing, the animation loop and input."""
import math
import time

import cairo
from gi.repository import Gdk, Gio, GLib, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from config import DESK, HOVER_DELAY, LEAVE_DELAY, REST_H, SURF_H, SURF_W, TOP, WAL, run
from paint import PAL, layout, text_size
from render import Render
from sources import Sources
from spring import Spring


class Island(Sources, Render, Gtk.Application):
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
            run(DESK, "window-menu")

    def on_scroll(self, ctl, dx, dy):
        if self.scene in ("media", "track", "osd") or (self.scene == "rest" and self.media):
            run(DESK, "osd", "volume", "-5" if dy > 0 else "+5")
        return True
