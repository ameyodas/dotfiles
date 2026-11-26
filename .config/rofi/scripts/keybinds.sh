#!/bin/bash
# Shortcut cheat sheet (Super+/): a searchable list of the Hyprland binds, read from
# binds.lua every time it opens so it never goes stale. Descriptions come from the
# "-- comment" after each bind, or from its command when there is no comment.

python3 -I - "$HOME/.config/hypr/modules/binds.lua" <<'PY' |
import html, re, sys

src = open(sys.argv[1]).read()
names = {"RETURN": "Enter", "SPACE": "Space", "Escape": "Esc", "left": "←", "right": "→", "up": "↑",
         "down": "↓", "mouse:272": "Left drag", "mouse:273": "Right drag", "mouse_down": "Scroll down",
         "mouse_up": "Scroll up", "mouse:278": "Mouse back", "mouse:277": "Mouse forward",
         "period": ".", "comma": ",", "slash": "/", "Print": "Print"}
media = {"XF86AudioMute": "Mute", "XF86AudioLowerVolume": "Volume down", "XF86AudioRaiseVolume": "Volume up",
         "XF86AudioPlay": "Play / pause", "XF86MonBrightnessDown": "Brightness down",
         "XF86MonBrightnessUp": "Brightness up", "Caps_Lock": "Caps Lock", "Num_Lock": "Num Lock"}
dsp = [("window.close", "Close window"), ("hl.dsp.exit", "Exit Hyprland"), ("fullscreen", "Fullscreen"),
       ("window.pseudo", "Pseudo-tile"), ("window.float", "Toggle floating"), ("window.drag", "Move window"),
       ("window.resize", "Resize window"), ('"r-1"', "Previous workspace"), ('"r+1"', "Next workspace"),
       ('"e+1"', "Next workspace"), ('"e-1"', "Previous workspace"), ('direction = "up"', "Focus window above"),
       ('direction = "down"', "Focus window below"), ("hl.dsp.global", "Hex dictation"),
       ("nav(\"Left\")", "Back (Alt+Left)"), ("nav(\"Right\")", "Forward (Alt+Right)")]

def key_label(raw):
    parts = [p.strip() for p in raw.split("+")]
    out = []
    for p in parts:
        out.append(names.get(p, media.get(p, p.capitalize() if p.isupper() and len(p) > 1 else p)))
    return " + ".join(out)

rows = []
for line in src.splitlines():
    m = re.match(r'\s*hl\.bind\((key\("([^"]+)"\)|"([^"]+)"),\s*(.*)', line)
    if not m:
        continue
    raw = ("Super + " + m.group(2)) if m.group(2) else m.group(3)
    rest = m.group(4)
    c = re.search(r'\)\s+--\s+(.*)$', line)          # a real Lua comment after the call, not "--option"
    comment = c.group(1).strip() if c else ""
    comment = re.split(r"\s*\((?:was|same as)\b|:\s", comment)[0].strip()   # drop notes / long explanations
    fixes = {"dwindle": "Pseudo-tile", "region -> clipboard": "Screenshot (region)",
             "hold to dictate": "Hex dictation (hold)", "Spotlight-style launcher": "Launcher (apps, calc, files, emoji, web)"}
    for k, v in fixes.items():
        if comment.startswith(k):
            comment = v
    desc = comment[:1].upper() + comment[1:]
    if not desc and raw.split(" + ")[-1] in media:
        desc = media[raw.split(" + ")[-1]]
    if raw == "ALT + SHIFT + Tab":
        desc = "Switch windows (reverse)"
    if not desc:
        for needle, label in dsp:
            if needle in rest:
                desc = label
                break
    if not desc:
        e = re.search(r'exec\((?:\[\[|")([^"\]]+)', rest) or re.search(r'osd\("([^"]+)"', rest)
        if e:
            cmd = e.group(1).split()[0].split("/")[-1]
            desc = {"kitty": "Terminal", "dolphin": "Files (Dolphin)", "hyprlock": "Lock screen",
                    "wallpaper-picker": "Wallpaper picker", "limusic-app": "Music (Limusic)",
                    "flatpak": "Zen Browser", "hyprshot": "Screenshot (full screen)",
                    "snappy-switcher": "Switch windows", "swaync-client": "Notification center"}.get(cmd, cmd)
    label = key_label(raw)
    if raw.startswith("XF86"):
        label = "Media key"
    elif raw in ("Caps_Lock", "Num_Lock"):
        desc = "Shows on/off pop-up"
    rows.append((label, desc or "—"))

rows.append(("Super + 1 … 0", "Go to workspace 1–10"))
rows.append(("Super + Shift + 1 … 0", "Move window to workspace 1–10"))

seen = set()
for k, d in rows:
    if (k, d) in seen:
        continue
    seen.add((k, d))
    print(f'<span font_family="JetBrainsMono Nerd Font Propo" size="small">{html.escape(k)}</span>'
          f'   <span alpha="70%">{html.escape(d)}</span>')
PY
rofi -dmenu -i -markup-rows -no-custom -p "" -matching fuzzy \
    -theme ~/.config/rofi/theme.rasi \
    -theme-str '
        window   { width: 620px; }
        entry    { placeholder: "Search shortcuts..."; }
        listview { lines: 12; spacing: 2px; }
        element  { padding: 7px 12px; }
        element-icon { enabled: false; }
        element-text { font: "SF Pro Text 10"; }
    ' >/dev/null
