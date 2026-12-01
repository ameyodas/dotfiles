#!/usr/bin/env python3
# Reads the Hyprland keybinds from binds.lua and describes each one. Shared by the
# shortcut cheat sheet (keybinds.sh, Super+/) and the command palette (palette.py).
# Descriptions come from the "-- comment" after each bind, or from its command.
#   binds.py [binds.lua]          cheat-sheet rows (Pango markup)
#   binds.py --tsv [binds.lua]    key \t label \t description \t runnable (1/0), one per bind
import html, os, re, sys

BINDS = os.path.expanduser("~/.config/hypr/modules/binds.lua")

names = {"RETURN": "Enter", "SPACE": "Space", "Escape": "Esc", "left": "←", "right": "→", "up": "↑",
         "down": "↓", "mouse:272": "Left drag", "mouse:273": "Right drag", "mouse_down": "Scroll down",
         "mouse_up": "Scroll up", "mouse:278": "Mouse back", "mouse:277": "Mouse forward",
         "period": ".", "comma": ",", "slash": "/", "grave": "`", "Print": "Print"}
media = {"XF86AudioMute": "Mute", "XF86AudioLowerVolume": "Volume down", "XF86AudioRaiseVolume": "Volume up",
         "XF86AudioPlay": "Play / pause", "XF86MonBrightnessDown": "Brightness down",
         "XF86MonBrightnessUp": "Brightness up", "Caps_Lock": "Caps Lock", "Num_Lock": "Num Lock"}
dsp = [("window.close", "Close window"), ("hl.dsp.exit", "Exit Hyprland"), ("fullscreen", "Fullscreen"),
       ("window.pseudo", "Pseudo-tile"), ("window.float", "Toggle floating"), ("window.drag", "Move window"),
       ("window.resize", "Resize window"), ('"r-1"', "Previous workspace"), ('"r+1"', "Next workspace"),
       ('"e+1"', "Next workspace"), ('"e-1"', "Previous workspace"), ('direction = "up"', "Focus window above"),
       ('direction = "down"', "Focus window below"), ("hl.dsp.global", "Hex dictation"),
       ("nav(\"Left\")", "Back (Alt+Left)"), ("nav(\"Right\")", "Forward (Alt+Right)")]
# binds that only make sense on the real key: mouse drags/buttons/scroll, hold-to-talk dictation
# and voice commands
not_runnable = re.compile(r"mouse|hl\.dsp\.global|nav\(|voice\.sh")


def key_label(raw):
    parts = [p.strip() for p in raw.split("+")]
    return " + ".join(names.get(p, media.get(p, p.capitalize() if p.isupper() and len(p) > 1 else p)) for p in parts)


def binds(path=BINDS):
    """[(raw key, label, description, runnable)] in file order, without duplicates."""
    rows = []
    lines = open(path).read().splitlines()
    for i, line in enumerate(lines):
        m = re.match(r'\s*hl\.bind\((key\("([^"]+)"\)|"([^"]+)"),\s*(.*)', line)
        if not m:
            continue
        raw = ("SUPER + " + m.group(2)) if m.group(2) else m.group(3)
        rest = m.group(4)
        c = re.search(r'\)\s+--\s+(.*)$', line)          # a real Lua comment after the call, not "--option"
        comment = c.group(1).strip() if c else ""
        if not c and rest.rstrip().endswith("function()"):    # multi-line bind: the comment is on its "end)"
            for nxt in lines[i + 1:]:
                e = re.match(r'end\)\s+--\s+(.*)$', nxt)
                if e or re.match(r'\s*hl\.bind\(', nxt):
                    comment = e.group(1).strip() if e else ""
                    break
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
            for needle, lbl in dsp:
                if needle in rest:
                    desc = lbl
                    break
        if not desc:
            e = re.search(r'exec\((?:\[\[|")([^"\]]+)', rest) or re.search(r'osd\("([^"]+)"', rest)
            if e:
                cmd = e.group(1).split()[0].split("/")[-1]
                desc = {"kitty": "Terminal", "dolphin": "Files (Dolphin)", "hyprlock": "Lock screen",
                        "wallpaper-picker": "Wallpaper picker", "limusic-app": "Music (Limusic)",
                        "flatpak": "Zen Browser", "hyprshot": "Screenshot (full screen)",
                        "snappy-switcher": "Switch windows", "swaync-client": "Notification center"}.get(cmd, cmd)
        label = key_label(raw.replace("SUPER + ", "Super + ", 1))
        if raw.startswith("XF86"):
            label = "Media key"
        elif raw in ("Caps_Lock", "Num_Lock"):
            desc = "Shows on/off pop-up"
        runnable = not (not_runnable.search(raw) or not_runnable.search(rest))
        rows.append((raw, label, desc or "—", runnable))

    seen, out = set(), []
    for r in rows:
        if (r[1], r[2]) in seen:
            continue
        seen.add((r[1], r[2]))
        out.append(r)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rows = binds(args[0] if args else BINDS)
    if "--tsv" in sys.argv:
        for raw, label, desc, run in rows:
            print(f"{raw}\t{label}\t{desc}\t{int(run)}")
        sys.exit()
    rows = [(l, d) for _, l, d, _ in rows]
    rows.append(("Super + 1 … 0", "Go to workspace 1–10"))
    rows.append(("Super + Shift + 1 … 0", "Move window to workspace 1–10"))
    for k, d in rows:
        print(f'<span font_family="JetBrainsMono Nerd Font Propo" size="small">{html.escape(k)}</span>'
              f'   <span alpha="70%">{html.escape(d)}</span>')
