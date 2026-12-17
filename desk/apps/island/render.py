"""Drawing the island: the pill, the scene cross-fade and each scene's contents. A mixin for Island."""
import math
import time

from gi.repository import PangoCairo

from config import GLYPH, ICON_FONT, ICON_NAMES, run
from paint import PAL, clock, draw_image, draw_text, layout, rounded, text_size


class Render:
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
            icon = ICON_NAMES.get(o.get("icon", ""), o.get("icon") if len(o.get("icon", "")) == 1 else "")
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
