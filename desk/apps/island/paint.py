"""Colours (the pywal palette) and the cairo / pango drawing helpers. Needs gi versions set first."""
import colorsys
import functools
import html
import json
import math
import re

import cairo
from gi.repository import Gdk, GdkPixbuf, Pango, PangoCairo

from config import FONT, WAL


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
        # same pick as theme-border.py: the most characterful swatch, evened out, a little brighter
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
