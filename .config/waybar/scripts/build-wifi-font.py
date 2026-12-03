"""Builds ~/.local/share/fonts/WifiLevels.ttf: the bar's Wi-Fi icon (Font Awesome "wifi" from
JetBrainsMono Nerd Font Propo: outer arc, inner arc, dot) in signal-strength variations.

  U+E000  the full icon, normal width              (drawn dimmed: the arcs you don't have)
  U+E001  dot only            } zero width, drawn back over the glyph before them,
  U+E002  dot + inner arc     } so "<dim E000>E001" = full icon with only the dot lit
  U+E003  dot + both arcs     }

  U+E010  the volume icon (Font Awesome "volume-up": speaker, three waves), the same way:
  U+E011  speaker only        } zero width, drawn back over U+E010
  U+E012  speaker + 1 wave    }
  U+E013  speaker + 2 waves   }
  U+E014  speaker + 3 waves   }

The bar's Wi-Fi icon (scripts/net-quiet.py) and the Wi-Fi menu (rofi/scripts/wifi.sh) pick one by
signal strength; the volume module picks one by volume (format-icons in config.jsonc).
setup.sh step 7 builds it (needs python-fonttools).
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


def contours_of(cp):
    """The glyph's advance width and its outline split into contours."""
    name = src.getBestCmap()[cp]
    rec = DecomposingRecordingPen(gs)
    gs[name].draw(rec)
    out, cur = [], []
    for op, args in rec.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            out.append(cur)
            cur = []
    return src["hmtx"][name][0], out


def top(c): return max(p[1] for _, args in c for p in args)
def right(c): return max(p[0] for _, args in c for p in args)


# Wi-Fi, ordered top to bottom: outer arc, inner arc, dot
adv, wifi = contours_of(0xF1EB)
outer, inner, dot = sorted(wifi, key=lambda c: -top(c))
# volume, ordered left to right: speaker, small wave, middle wave, big wave
vadv, vol = contours_of(0xF028)
speaker, wave1, wave2, wave3 = sorted(vol, key=right)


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
    "vol": glyph([speaker, wave1, wave2, wave3]),
    "vol0": glyph([speaker], -vadv),
    "vol1": glyph([speaker, wave1], -vadv),
    "vol2": glyph([speaker, wave1, wave2], -vadv),
    "vol3": glyph([speaker, wave1, wave2, wave3], -vadv),
}
full_width = {"full": adv, "vol": vadv}
fb = FontBuilder(src["head"].unitsPerEm, isTTF=True)
fb.setupGlyphOrder(list(glyphs))
fb.setupCharacterMap({0xE000: "full", 0xE001: "lit1", 0xE002: "lit2", 0xE003: "lit3",
                      0xE010: "vol", 0xE011: "vol0", 0xE012: "vol1", 0xE013: "vol2", 0xE014: "vol3"})
fb.setupGlyf(glyphs)
# left side bearing = the glyph's real left edge (negative for the shifted ones), or the
# renderer puts them back at the pen position instead of over the previous glyph
for g in glyphs.values():
    g.recalcBounds(None)
fb.setupHorizontalMetrics({n: (full_width.get(n, 0), getattr(g, "xMin", 0)) for n, g in glyphs.items()})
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
