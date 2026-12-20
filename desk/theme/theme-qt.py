#!/usr/bin/env python3
"""KDE / Qt colours (and through them GTK's) from the wallpaper palette.

Writes ~/.local/share/color-schemes/Wal.colors and applies it with plasma-apply-colorscheme, which
copies it into ~/.config/kdeglobals and tells running apps:
  - Qt apps (Darkly style, Dolphin, Kate, ...) repaint live;
  - KDE's gtkconfig module (kded6) rewrites ~/.config/gtk-3.0/colors.css and gtk-4.0/colors.css
    from it, so GTK apps (Breeze GTK) use the same colours: GTK 3 apps live, GTK 4 on restart.

The look stays quiet (no Breeze blue): dark grey surfaces with a faint tint of the wallpaper's
background and the wallpaper's foreground for text.

The accent (ACCENT) is a neutral grey by default: selection, focus rings, checkboxes, sliders,
progress bars, hover outlines and links are all shades of grey, like the original grey highlight.
ACCENT = "border" uses the window-border tint (theme-border.py's active_border) instead, so a
focused field matches the focused window's border:
  - links and KDE's focus/hover decoration: the tint itself (GTK's focus ring uses these);
  - the selection colour, which Darkly uses for focus rings, checkboxes, sliders, progress bars and
    selected rows: the tint mixed toward grey (ACCENT_STRENGTH), a dusty version of it.

Run by theme-border.py (every walset, and setup.sh step 8). Run it by hand after editing.
"""
import colorsys
import json
import os
import re
import shutil
import subprocess

HOME = os.path.expanduser("~")
WAL = os.path.join(HOME, ".cache", "wal")
SCHEMES = os.path.join(HOME, ".local", "share", "color-schemes")
NAMES = ("Wal", "WalAlt")   # plasma-apply-colorscheme won't re-apply the current name: alternate
ACCENT = "grey"             # "grey" (neutral, like before) or "border" (the window-border tint)
ACCENT_STRENGTH = 0.6       # "border" only: share of the tint in the selection colour (0 = grey, 1 = full)

with open(os.path.join(WAL, "colors.json")) as f:
    pal = json.load(f)


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def kde(c):
    return ",".join(str(round(max(0, min(1, v)) * 255)) for v in c)


def mix(a, b, t):
    """t of a, the rest b."""
    return tuple(x * t + y * (1 - t) for x, y in zip(a, b))


def accent():
    """The window-border tint theme-border.py chose (opaque), or a neutral grey."""
    try:
        m = re.search(r'active_border\s*=\s*"rgba\(([0-9a-f]{6})', open(os.path.join(WAL, "colors-hyprland.lua")).read())
        if m:
            return rgb(m.group(1))
    except OSError:
        pass
    return rgb("707680")


bg, fg = rgb(pal["special"]["background"]), rgb(pal["special"]["foreground"])
bh, _, bs = colorsys.rgb_to_hls(*bg)
tint_s = min(bs, 0.12)                       # a faint tint of the wallpaper, never a colour


def grey(l, s=None):
    return colorsys.hls_to_rgb(bh, l, tint_s if s is None else min(bs, s))


# surfaces, from darkest (content) to lightest; lightness close to Breeze Dark's
view, view_alt = grey(0.080), grey(0.112)
window, window_alt = grey(0.130), grey(0.160)
button, button_alt = grey(0.160), grey(0.200)
selection_alt = grey(0.215)

fh, fl, fs = colorsys.rgb_to_hls(*fg)
text = fg
bright = colorsys.hls_to_rgb(fh, max(fl, 0.95), fs)
dim = mix(fg, window, 0.62)

if ACCENT == "border":
    acc = accent()
    # Darkly (like Breeze 6) draws focus rings, checkboxes, sliders and list selections in the
    # selection colour, so that is where the accent has to go to show at all. Mixed toward grey:
    # on screen the 70%-opaque window border looks about this muted too.
    selection = mix(acc, grey(0.31), ACCENT_STRENGTH)
    hover = mix(acc, grey(0.45), 0.55)      # hover outlines: the accent, softened
    link, visited = acc, mix(acc, dim, 0.5)
else:
    # the original grey highlight (selection 74,78,87, focus 112,118,128), in the wallpaper's faint tint
    acc = hover = grey(0.47, 0.07)          # less tint than the surfaces: reads as plain grey
    selection = grey(0.31, 0.08)
    link, visited = grey(0.74, 0.07), grey(0.60, 0.07)  # light grey (links are underlined), visited a step dimmer

# status colours: Breeze's, unchanged
negative, neutral, positive = rgb("da4453"), rgb("f67400"), rgb("27ae60")


def group(bg_normal, bg_alt, fg_normal=text, fg_active=text, fg_inactive=dim, link=link,
          neg=negative, neu=neutral, pos=positive):
    return {
        "BackgroundAlternate": bg_alt, "BackgroundNormal": bg_normal,
        "DecorationFocus": acc, "DecorationHover": hover,
        "ForegroundActive": fg_active, "ForegroundInactive": fg_inactive, "ForegroundLink": link,
        "ForegroundNegative": neg, "ForegroundNeutral": neu, "ForegroundNormal": fg_normal,
        "ForegroundPositive": pos, "ForegroundVisited": visited,
    }


groups = {
    "Colors:View": group(view, view_alt),
    "Colors:Window": group(window, window_alt),
    "Colors:Button": group(button, button_alt),
    "Colors:Header": group(button, window),
    "Colors:Header][Inactive": group(window, button),
    "Colors:Tooltip": group(button, window),
    "Colors:Complementary": group(window, button_alt),
    "Colors:Selection": group(selection, selection_alt, fg_normal=bright, fg_active=bright,
                              neg=mix(negative, selection, 0.8), neu=mix(neutral, selection, 0.8),
                              pos=mix(positive, selection, 0.6)),
}


def write_scheme(name):
    lines = [
        "# generated by ~/.local/bin/desk theme-qt from the pywal palette",
        "[ColorEffects:Disabled]", "Color=56,56,56", "ColorAmount=0", "ColorEffect=0",
        "ContrastAmount=0.65", "ContrastEffect=1", "IntensityAmount=0.1", "IntensityEffect=2", "",
        "[ColorEffects:Inactive]", "ChangeSelectionColor=true", "Color=112,111,110", "ColorAmount=0.025",
        "ColorEffect=2", "ContrastAmount=0.1", "ContrastEffect=2", "Enable=false",
        "IntensityAmount=0", "IntensityEffect=0", "",
    ]
    for g, keys in groups.items():
        lines.append(f"[{g}]")
        lines += [f"{k}={kde(v)}" for k, v in keys.items()]
        lines.append("")
    lines += ["[General]", f"ColorScheme={name}", f"Name={name}", "shadeSortColumn=true", "",
              "[KDE]", "contrast=4", "",
              "[WM]", f"activeBackground={kde(button)}", f"activeBlend={kde(bright)}",
              f"activeForeground={kde(text)}", f"inactiveBackground={kde(window)}",
              f"inactiveBlend={kde(dim)}", f"inactiveForeground={kde(dim)}", ""]
    os.makedirs(SCHEMES, exist_ok=True)
    path = os.path.join(SCHEMES, f"{name}.colors")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)


def current():
    try:
        out = subprocess.run(["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    return out


def main():
    name = NAMES[1] if current() == NAMES[0] else NAMES[0]
    write_scheme(name)
    other = os.path.join(SCHEMES, f"{NAMES[1] if name == NAMES[0] else NAMES[0]}.colors")
    if not shutil.which("plasma-apply-colorscheme"):
        print("theme-qt: plasma-apply-colorscheme not found (plasma-workspace); scheme written only")
        return
    r = subprocess.run(["plasma-apply-colorscheme", name], capture_output=True, text=True, timeout=20)
    if r.returncode == 0 and os.path.exists(other):
        os.remove(other)                      # keep just the one in the colour-scheme list
    # kded's GTK sync also writes its own font spelling into GTK's settings: gtk-keep.py puts the
    # rice's back once it's done (in the background, so walset doesn't wait). The window buttons come
    # from KWin's config, which setup.sh empties, so kded writes "no buttons" by itself.
    subprocess.Popen([os.path.join(os.path.dirname(os.path.realpath(__file__)), "gtk-keep.py")],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    print("qt:", name, kde(acc), "" if r.returncode == 0 else (r.stdout + r.stderr).strip())


if __name__ == "__main__":
    main()
