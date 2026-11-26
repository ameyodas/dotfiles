"""Builds ~/.local/share/fonts/WifiLevels.ttf: the bar's Wi-Fi icon (Font Awesome "wifi" from
JetBrainsMono Nerd Font Propo: outer arc, inner arc, dot) in signal-strength variations.

  U+E000  the full icon, normal width              (drawn dimmed: the arcs you don't have)
  U+E001  dot only            } zero width, drawn back over the glyph before them,
  U+E002  dot + inner arc     } so "<dim E000>E001" = full icon with only the dot lit
  U+E003  dot + both arcs     }

Waybar's network module picks one by signal strength (format-icons in config.jsonc), and so
does the Wi-Fi menu (rofi/scripts/wifi.sh). setup.sh step 7 builds it (needs python-fonttools).
Rebuild by hand:  python3 ~/.config/waybar/scripts/build-wifi-font.py
     (or, without python-fonttools:  uv run --no-project --with fonttools python <this file>)
"""
import os
import subprocess

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

SRC = "/usr/share/fonts/TTF/JetBrainsMonoNerdFontPropo-Regular.ttf"
OUT = os.path.expanduser("~/.local/share/fonts/WifiLevels.ttf")

src = TTFont(SRC)
gs = src.getGlyphSet()
name = src.getBestCmap()[0xF1EB]
adv = src["hmtx"][name][0]

rec = DecomposingRecordingPen(gs)
gs[name].draw(rec)
# split the outline into its contours, ordered top to bottom: outer arc, inner arc, dot
contours, cur = [], []
for op, args in rec.value:
    cur.append((op, args))
    if op in ("closePath", "endPath"):
        contours.append(cur)
        cur = []
contours.sort(key=lambda c: -max(p[1] for _, args in c for p in args))
outer, inner, dot = contours


def glyph(parts, shift=0):
    pen = TTGlyphPen(None)
    tp = TransformPen(pen, (1, 0, 0, 1, shift, 0))
    for part in parts:
        for op, args in part:
            getattr(tp, op)(*args)
    return pen.glyph()


glyphs = {
    ".notdef": TTGlyphPen(None).glyph(),
    "full": glyph([outer, inner, dot]),
    "lit1": glyph([dot], -adv),
    "lit2": glyph([inner, dot], -adv),
    "lit3": glyph([outer, inner, dot], -adv),
}
fb = FontBuilder(src["head"].unitsPerEm, isTTF=True)
fb.setupGlyphOrder(list(glyphs))
fb.setupCharacterMap({0xE000: "full", 0xE001: "lit1", 0xE002: "lit2", 0xE003: "lit3"})
fb.setupGlyf(glyphs)
# left side bearing = the glyph's real left edge (negative for the shifted ones), or the
# renderer puts them back at the pen position instead of over the previous glyph
for g in glyphs.values():
    g.recalcBounds(None)
fb.setupHorizontalMetrics({n: (adv if n == "full" else 0, getattr(g, "xMin", 0)) for n, g in glyphs.items()})
hhea = src["hhea"]
fb.setupHorizontalHeader(ascent=hhea.ascent, descent=hhea.descent)
fb.setupNameTable({"familyName": "WifiLevels", "styleName": "Regular"})
os2 = src["OS/2"]
fb.setupOS2(sTypoAscender=os2.sTypoAscender, sTypoDescender=os2.sTypoDescender,
            sTypoLineGap=os2.sTypoLineGap, usWinAscent=os2.usWinAscent, usWinDescent=os2.usWinDescent)
fb.setupPost()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fb.save(OUT)
subprocess.run(["fc-cache", "-f", os.path.dirname(OUT)], check=False)
print("wrote", OUT)
