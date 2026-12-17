"""The two things drawn with cairo: the concentric activity rings and the CPU graph (plus the
small colour dot beside each metric)."""
import math
from collections import deque

import cairo
from gi.repository import Gtk, Pango, PangoCairo

from settings import C_CPU, C_GPU, C_MEM, HISTORY, PAD, WIDTH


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


def dot(rgb):
    area = Gtk.DrawingArea(content_width=8, content_height=8, valign=Gtk.Align.CENTER)

    def draw(_a, cr, w, h):
        cr.set_source_rgba(*area.rgb, 1)
        cr.arc(w / 2, h / 2, 4, 0, 2 * math.pi)
        cr.fill()
    area.rgb = rgb
    area.set_draw_func(draw)
    return area
