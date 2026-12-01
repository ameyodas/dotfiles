#!/usr/bin/env -S python3 -I
"""Herdr app theme from the wallpaper palette -> ~/.config/herdr-app/themes/wal.json

Terminal colours are pywal's, lifted to make up for the window fade (see OPACITY). The window's panel
colours are the wallpaper background with alpha, so Hyprland's blur shows through them like it
does through kitty; the outline is the same faint white as rofi and the overview, and the accent
is the window-border tint (same pick as wal-border.py). The `glass` layout uses this theme.
Runs from wal-border.py (i.e. on every walset); Herdr reloads the theme live.
"""
import colorsys
import json
import os

WAL = os.path.expanduser("~/.cache/wal")
OUT = os.path.expanduser("~/.config/herdr-app/themes/wal.json")

# Hyprland fades the whole Herdr window (the `glass-herdr` rule's active opacity in
# hyprland.lua), text included. Text colours are drawn brighter to make up for it, so after the
# fade they land near pywal's own colours. Keep this equal to that rule's first number.
OPACITY = 0.7
BLUR_L = 0.2  # rough lightness of the blurred wallpaper behind the window

with open(os.path.join(WAL, "colors.json")) as f:
    pal = json.load(f)
bg, fg = pal["special"]["background"], pal["special"]["foreground"]
cursor = pal["special"].get("cursor", fg)
c = pal["colors"]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def hexc(t, a=None):
    s = "#" + "".join(f"{round(max(0, min(1, v)) * 255):02x}" for v in t)
    return s if a is None else s + f"{round(a * 255):02x}"


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def lightness(hexstr):
    return colorsys.rgb_to_hls(*rgb(hexstr))[1]


# One gain for every text colour, so they keep their order and stay distinct: as much as the
# fade takes away, but no more than brings the foreground to near-white.
GAIN = max(1.0, min((1 - (1 - OPACITY) * BLUR_L) / OPACITY, 0.95 / lightness(fg)))


def lift(hexstr):
    """Brighter text colour to make up for the window fade (hue and saturation kept)."""
    h, l, s = colorsys.rgb_to_hls(*rgb(hexstr))
    return hexc(colorsys.hls_to_rgb(h, min(0.95, l * GAIN), s))


# accent: same swatch and treatment as the Hyprland active border (wal-border.py), but opaque
swatches = [rgb(c[f"color{i}"]) for i in range(1, 7)]
best = max(swatches, key=lambda s: (lambda h, l, sat: sat * (1 - abs(l - 0.55)))(*colorsys.rgb_to_hls(*s)))
h, l, s = colorsys.rgb_to_hls(*best)
accent = colorsys.hls_to_rgb(h, min(max(l, 0.62), 0.74), min(s, 0.45))

B, F = rgb(bg), rgb(fg)
theme = {
    "background": bg,
    "foreground": lift(fg),
    "cursor": lift(cursor),
    "selection": hexc(mix(B, F, 0.28)),
    # color0 stays: programs use it as a background
    "ansi": [c["color0"]] + [lift(c[f"color{i}"]) for i in range(1, 16)],
    "colors": {
        "canvas": hexc(B, 0.30),   # whole window: light tint over the blur
        "chrome": hexc(B, 0.50),   # sidebar, on top of canvas
        "surface": hexc(B, 0.40),
        "hover": hexc(F, 0.08),
        "selected": hexc(F, 0.13),
        "raised": hexc(F, 0.10),
        "border": "#ffffff33",     # rofi / overview outline
        "accent": hexc(accent),
        "accent_foreground": bg,
    },
}

tmp = OUT + ".tmp"
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(tmp, "w") as f:
    json.dump(theme, f, indent=2)
    f.write("\n")
os.replace(tmp, OUT)  # atomic: Herdr never reads a half-written theme
print("herdr theme:", OUT)
