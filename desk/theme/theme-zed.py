#!/usr/bin/env python3
"""Zed theme from the wallpaper palette -> ~/.config/zed/themes/wal.json ("Wal")

Same colours as Neovim (nvim/lua/plugins/colorscheme.lua): pywal's hues, lifted to a readable
lightness and saturation, in the same roles (tokyonight's). The window is glass like kitty: the
background is the wallpaper's dark colour at kitty's opacity, so Hyprland's blur shows through,
and the editor, panels and terminal draw nothing over it. Popups stay nearly solid so the code
under them doesn't show through. Outlines and the focus colour are the rice's: faint white, and
the window-border tint (theme-border.py's pick).
Runs from theme-border.py (i.e. on every walset); Zed reloads the theme live.
"""
import colorsys
import json
import os

WAL = os.path.expanduser("~/.cache/wal/colors.json")
OUT = os.path.expanduser("~/.config/zed/themes/wal.json")
GLASS = 0.70   # kitty's background_opacity

try:
    with open(WAL) as f:
        pal = json.load(f)
except (OSError, ValueError):
    raise SystemExit(0)   # no palette yet (pywal not run): Zed keeps its own theme
c = pal["colors"]
BG, FG = pal["special"]["background"], pal["special"]["foreground"]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def hexc(h, a=None):
    t = rgb(h) if isinstance(h, str) else h
    s = "#" + "".join(f"{round(max(0, min(1, v)) * 255):02x}" for v in t)
    return s if a is None else s + f"{round(a * 255):02x}"


def mix(a, b, t):
    return hexc(tuple(x + (y - x) * t for x, y in zip(rgb(a), rgb(b))))


def tune(col, l=0.70, smin=0.30, smax=0.65):
    """Same hue, lightness and saturation pulled into a readable range (as Neovim's tune())."""
    h, _, s = colorsys.rgb_to_hls(*rgb(col))
    return hexc(colorsys.hls_to_rgb(h, l, max(smin, min(smax, s))))


# ---- the palette: Neovim's wal_palette(), same names ----
red, green, yellow = tune(c["color1"]), tune(c["color2"]), tune(c["color3"])
blue, magenta, cyan = tune(c["color4"]), tune(c["color5"]), tune(c["color6"])
orange = tune(c["color3"], 0.72, 0.40)
green1 = tune(c["color6"], 0.74)
teal = tune(c["color6"], 0.62)
blue1 = tune(c["color4"], 0.76)
blue5 = tune(c["color4"], 0.80)
blue6 = tune(c["color6"], 0.85)
purple = tune(c["color5"], 0.64)
comment = tune(c["color8"], 0.55, 0.05, 0.25)
bg_dark = mix(BG, "#000000", 0.25)
fg_dark = mix(FG, BG, 0.15)

# accent: the window-border tint (theme-border.py), opaque
sw = [rgb(c[f"color{i}"]) for i in range(1, 7)]
best = max(sw, key=lambda s: (lambda h, l, sat: sat * (1 - abs(l - 0.55)))(*colorsys.rgb_to_hls(*s)))
h, l, s = colorsys.rgb_to_hls(*best)
ACCENT = hexc(colorsys.hls_to_rgb(h, min(max(l, 0.62), 0.74), min(s, 0.45)))

CLEAR = "#00000000"


def fg(a):        # the foreground as a faint wash (hover, outlines, guides)
    return hexc(FG, a)


def status(col):  # a status colour with its soft background and border
    return {"": col, ".background": hexc(col, 0.12), ".border": hexc(col, 0.45)}


style = {
    "background.appearance": "blurred",
    "background": hexc(BG, GLASS),
    # surfaces over the glass: popups / palettes nearly solid so code doesn't show through them
    "elevated_surface.background": hexc(bg_dark, 0.96),
    "surface.background": hexc(bg_dark, 0.92),
    "panel.background": CLEAR,
    "panel.overlay_background": hexc(bg_dark, 0.96),
    "panel.focused_border": hexc(ACCENT, 0.45),
    "pane.focused_border": CLEAR,
    "pane_group.border": fg(0.08),
    "title_bar.background": hexc(bg_dark, 0.30),
    "title_bar.inactive_background": hexc(bg_dark, 0.30),
    "status_bar.background": hexc(bg_dark, 0.30),
    "toolbar.background": CLEAR,
    "tab_bar.background": hexc(bg_dark, 0.30),
    "tab.inactive_background": CLEAR,
    "tab.active_background": fg(0.06),
    "drop_target.background": hexc(ACCENT, 0.12),
    "drop_target.border": hexc(ACCENT, 0.6),
    # outlines: faint white like rofi and the overview
    "border": fg(0.08),
    "border.variant": fg(0.06),
    "border.focused": hexc(ACCENT, 0.55),
    "border.selected": hexc(ACCENT, 0.7),
    "border.transparent": CLEAR,
    "border.disabled": fg(0.04),
    # buttons, list rows
    "element.background": fg(0.06),
    "element.hover": fg(0.08),
    "element.active": fg(0.13),
    "element.selected": fg(0.11),
    "element.disabled": fg(0.03),
    "element.selection_background": hexc(ACCENT, 0.30),
    "ghost_element.background": CLEAR,
    "ghost_element.hover": fg(0.08),
    "ghost_element.active": fg(0.13),
    "ghost_element.selected": fg(0.11),
    "ghost_element.disabled": CLEAR,
    # text and icons
    "text": FG,
    "text.muted": mix(FG, BG, 0.30),
    "text.placeholder": mix(FG, BG, 0.50),
    "text.disabled": mix(FG, BG, 0.60),
    "text.accent": ACCENT,
    "icon": fg_dark,
    "icon.muted": mix(FG, BG, 0.40),
    "icon.disabled": mix(FG, BG, 0.60),
    "icon.placeholder": mix(FG, BG, 0.50),
    "icon.accent": ACCENT,
    "link_text.hover": teal,
    # editor
    "editor.foreground": FG,
    "editor.background": CLEAR,
    "editor.gutter.background": CLEAR,
    "editor.subheader.background": hexc(bg_dark, 0.40),
    "editor.active_line.background": fg(0.04),
    "editor.highlighted_line.background": fg(0.06),
    "editor.line_number": mix(BG, FG, 0.30),
    "editor.active_line_number": fg_dark,
    "editor.hover_line_number": mix(BG, FG, 0.55),
    "editor.invisible": fg(0.18),
    "editor.wrap_guide": fg(0.05),
    "editor.active_wrap_guide": fg(0.08),
    "editor.indent_guide": fg(0.06),
    "editor.indent_guide_active": fg(0.15),
    "editor.document_highlight.read_background": hexc(blue, 0.12),
    "editor.document_highlight.write_background": hexc(blue, 0.20),
    "editor.document_highlight.bracket_background": hexc(ACCENT, 0.20),
    "editor.debugger_active_line.background": hexc(yellow, 0.12),
    "search.match_background": hexc(blue, 0.25),
    "search.active_match_background": hexc(orange, 0.40),
    "scrollbar.thumb.background": fg(0.10),
    "scrollbar.thumb.hover_background": fg(0.18),
    "scrollbar.thumb.active_background": fg(0.24),
    "scrollbar.thumb.border": CLEAR,
    "scrollbar.track.background": CLEAR,
    "scrollbar.track.border": CLEAR,
    "minimap.thumb.background": fg(0.08),
    "minimap.thumb.hover_background": fg(0.14),
    "minimap.thumb.active_background": fg(0.20),
    "minimap.thumb.border": CLEAR,
    # git
    "version_control.added": green,
    "version_control.modified": blue,
    "version_control.deleted": red,
    "version_control.renamed": cyan,
    "version_control.conflict": orange,
    "version_control.ignored": mix(FG, BG, 0.60),
    "version_control.word_added": hexc(green, 0.25),
    "version_control.word_deleted": hexc(red, 0.25),
    "version_control.conflict_marker.ours": hexc(green, 0.15),
    "version_control.conflict_marker.theirs": hexc(blue, 0.15),
    # Vim mode label in the status bar: quiet coloured text, no blocks
    **{f"vim.{m}.background": CLEAR for m in
       ("normal", "insert", "replace", "visual", "visual_line", "visual_block", "helix_normal", "helix_select")},
    "vim.normal.foreground": mix(FG, BG, 0.30),
    "vim.helix_normal.foreground": mix(FG, BG, 0.30),
    "vim.insert.foreground": green,
    "vim.replace.foreground": red,
    **{f"vim.{m}.foreground": magenta for m in ("visual", "visual_line", "visual_block", "helix_select")},
    "vim.yank.background": hexc(orange, 0.35),
    "debugger.accent": red,
    # terminal: transparent like the editor; pywal's colours, lifted like Neovim's
    "terminal.background": CLEAR,
    "terminal.ansi.background": CLEAR,
    "terminal.foreground": FG,
    "terminal.bright_foreground": FG,
    "terminal.dim_foreground": mix(FG, BG, 0.30),
}
for name, col in (("conflict", orange), ("created", green), ("deleted", red), ("error", red),
                  ("hidden", mix(FG, BG, 0.50)), ("hint", comment), ("ignored", mix(FG, BG, 0.60)),
                  ("info", blue), ("modified", blue), ("predictive", comment), ("renamed", cyan),
                  ("success", green), ("unreachable", mix(FG, BG, 0.50)), ("warning", yellow)):
    for suffix, v in status(col).items():
        style[name + suffix] = v

ansi = {"black": c["color0"], "red": red, "green": green, "yellow": yellow, "blue": blue,
        "magenta": magenta, "cyan": cyan, "white": c["color7"]}
for n, col in ansi.items():
    style[f"terminal.ansi.{n}"] = col
    style[f"terminal.ansi.bright_{n}"] = c["color8"] if n == "black" else (
        c["color15"] if n == "white" else tune(col, 0.78))
    style[f"terminal.ansi.dim_{n}"] = mix(col, BG, 0.30)

# other people's cursors in a shared session; the first is yours
style["players"] = [{"cursor": col, "background": col, "selection": hexc(col, 0.28)}
                    for col in (ACCENT, green, magenta, orange, cyan, red, yellow, blue)]
style["players"][0]["selection"] = hexc(blue, 0.30)
style["accents"] = [hexc(col, 0.85) for col in (blue, magenta, cyan, orange, green, red)]


def syn(col, italic=False, bold=False):
    d = {"color": col}
    if italic:
        d["font_style"] = "italic"
    if bold:
        d["font_weight"] = 700
    return d


style["syntax"] = {
    "comment": syn(comment, italic=True),
    "comment.doc": syn(mix(comment, FG, 0.25), italic=True),
    "keyword": syn(purple),
    "function": syn(blue),
    "function.builtin": syn(cyan),
    "constructor": syn(magenta),
    "type": syn(blue1),
    "type.builtin": syn(blue1),
    "variable": syn(FG),
    "variable.parameter": syn(yellow),
    "variable.special": syn(red),
    "property": syn(green1),
    "attribute": syn(green1),
    "label": syn(blue),
    "namespace": syn(cyan),
    "string": syn(green),
    "string.escape": syn(magenta),
    "string.regex": syn(blue6),
    "string.special": syn(blue6),
    "string.special.symbol": syn(orange),
    "number": syn(orange),
    "boolean": syn(orange),
    "constant": syn(orange),
    "constant.builtin": syn(orange),
    "enum": syn(orange),
    "variant": syn(orange),
    "operator": syn(blue5),
    "punctuation": syn(fg_dark),
    "punctuation.bracket": syn(fg_dark),
    "punctuation.delimiter": syn(blue5),
    "punctuation.special": syn(blue5),
    "punctuation.list_marker": syn(orange),
    "punctuation.markup": syn(orange),
    "tag": syn(red),
    "selector": syn(magenta),
    "selector.pseudo": syn(cyan),
    "preproc": syn(cyan),
    "embedded": syn(FG),
    "title": syn(blue, bold=True),
    "emphasis": syn(FG, italic=True),
    "emphasis.strong": syn(FG, bold=True),
    "link_text": syn(teal),
    "link_uri": syn(teal, italic=True),
    "text.literal": syn(green),
    "primary": syn(FG),
    "hint": syn(comment),
    "predictive": syn(comment, italic=True),
    "diff.plus": syn(green),
    "diff.minus": syn(red),
}

theme = {
    "$schema": "https://zed.dev/schema/themes/v0.2.0.json",
    "name": "Wal",
    "author": "generated by desk theme-zed from the wallpaper",
    "themes": [{"name": "Wal", "appearance": "dark", "style": style}],
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
tmp = OUT + ".tmp"
with open(tmp, "w") as f:
    json.dump(theme, f, indent=2)
    f.write("\n")
os.replace(tmp, OUT)  # atomic: Zed never reads a half-written theme
print("zed theme:", OUT)
