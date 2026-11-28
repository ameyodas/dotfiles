#!/usr/bin/env python3
# Command palette (Super+Shift+Space): one searchable list of everything this setup can do.
#   - toggles and actions that have no key (night light, do not disturb, blur, gaps, random
#     wallpaper, power profile, restart the bar, ...), showing their current state
#   - every keybind from binds.lua, with its key, run exactly as pressing the key would
#     (through hypr/modules/palette.lua)
# Things you run often float to the top (history in ~/.cache/palette/history.json).
# Fuzzy search: "nl" finds Night light, "rw" Random wallpaper.
#   palette.py           open it
#   palette.py --list    print the entries instead (id, title, state/key, command)
import html, json, os, shlex, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import binds  # noqa: E402

HOME = os.path.expanduser("~")
HYPR = f"{HOME}/.config/hypr/scripts"
ROFI = f"{HOME}/.config/rofi/scripts"
HISTORY = f"{HOME}/.cache/palette/history.json"
ICON_FONT = "JetBrainsMono Nerd Font Mono"


def sh(cmd, timeout=1.0):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


def option(name):
    """A Hyprland option's value: bool/int/float, or the text of gaps-like values."""
    try:
        o = json.loads(sh(f"hyprctl getoption {name} -j"))
    except Exception:
        return None
    for k in ("bool", "int", "float", "css", "str"):
        if k in o:
            return o[k]


def on_off(flag):
    return "on" if flag else "off"


def lua(expr):
    """Command that runs a Lua dispatcher/function inside Hyprland."""
    return "hyprctl dispatch " + shlex.quote(expr)


def entries():
    # current states, queried in parallel so the palette opens fast
    queries = {
        "gaps": lambda: str(option("general:gaps_out") or "0").split()[0],
        "blur": lambda: option("decoration:blur:enabled"),
        "anim": lambda: option("animations:enabled"),
        "dim": lambda: option("decoration:dim_inactive"),
        "profile": lambda: sh("busctl get-property net.hadess.PowerProfiles /net/hadess/PowerProfiles "
                              "net.hadess.PowerProfiles ActiveProfile").split('"')[1:2],
        "caffeine": lambda: sh(f"{HYPR}/caffeine.sh status") or "off",
        "bt": lambda: "Powered: yes" in sh("bluetoothctl show", 0.6),
        "dnd": lambda: sh("swaync-client -D") == "true",
        "night": lambda: bool(sh("pgrep -x hyprsunset")),
    }
    with ThreadPoolExecutor(len(queries)) as pool:
        futures = {k: pool.submit(f) for k, f in queries.items()}
        st = {k: f.result() for k, f in futures.items()}
    profile = (st["profile"] or [""])[0].replace("-", " ")

    # (id, icon, title, state or key, command)
    rows = [
        ("nightlight", "󰖔", "Night light", on_off(st["night"]), f"{HYPR}/nightlight.sh"),
        ("dnd", "󰂛", "Do not disturb", on_off(st["dnd"]), "swaync-client -d -sw"),
        ("caffeine", "󰅶", "Caffeine (next mode)", st["caffeine"].replace("-", " "), f"{HYPR}/caffeine.sh next"),
        ("caffeine-off", "󰾪", "Caffeine off", "", f"{HYPR}/caffeine.sh off"),
        ("profile", "󰾅", "Power profile (next)", profile, f"{HOME}/.config/waybar/scripts/power-profile.sh"),
        ("bluetooth", "󰂯", "Bluetooth", on_off(st["bt"]),
         "sh -c 'if bluetoothctl show | grep -q \"Powered: yes\"; then bluetoothctl power off; else bluetoothctl power on; fi'"),
        ("wifi", "󰖩", "Wi-Fi networks", "", f"{ROFI}/wifi.sh"),
        ("wallpaper-random", "󰸉", "Random wallpaper", "", f"{HYPR}/wallpaper-picker.py --random"),
        ("blur", "󰂵", "Blur", on_off(st["blur"]),
         lua('require("modules.palette").toggle("blur")')),
        ("animations", "󰕮", "Animations", on_off(st["anim"]),
         lua('require("modules.palette").toggle("animations")')),
        ("gaps", "󰕰", "Gaps between windows", on_off(st["gaps"] != "0"),
         lua('require("modules.palette").toggle("gaps")')),
        ("dim", "󰃝", "Dim other windows", on_off(st["dim"]),
         lua('require("modules.palette").toggle("dim")')),
        ("phone", "󰄜", "Phone (KDE Connect)", "", f"{ROFI}/phone.sh"),
        ("dotfiles", "󰏘", "Edit dotfiles", "", f"kitty --directory {HOME}/dotfiles nvim ."),
        ("reload", "󰑓", "Reload Hyprland", "", "hyprctl reload"),
        ("waybar", "󰜉", "Restart the bar", "", "systemctl --user restart waybar.service"),
        ("suspend", "󰤄", "Suspend", "", "systemctl suspend"),
        ("logout", "󰍃", "Log out", "", lua("hl.dsp.exit()")),
        ("reboot", "󰜉", "Restart", "", "systemctl reboot"),
        ("poweroff", "󰐥", "Shut down", "", "systemctl poweroff"),
    ]

    skip = {"ALT + Tab", "ALT + SHIFT + Tab", "SUPER + SHIFT + SPACE"}  # need a held key / is this palette
    for raw, label, desc, runnable in binds.binds():
        if not runnable or raw in skip:
            continue
        if raw.startswith("XF86"):
            label = ""
        desc = desc.split(" (")[0]
        rows.append(("key:" + raw, icon_for(desc), desc, label,
                     lua(f'require("modules.palette").run("{raw}")')))
    return rows


def icon_for(desc):
    d = desc.lower()
    for words, icon in [(("monitor", "btop", "widget"), "󰍛"), (("terminal", "drop-down"), "󰆍"), (("close",), "󰅖"), (("lock",), "󰌾"),
                        (("screenshot",), "󰹑"), (("recording",), "󰑋"), (("clipboard",), "󰅌"),
                        (("wallpaper",), "󰸉"), (("launcher",), "󰀻"), (("file",), "󰉋"),
                        (("music", "play"), "󰝚"), (("volume", "mute"), "󰕾"), (("brightness",), "󰃠"),
                        (("workspace", "overview"), "󰕰"), (("focus",), "󰁔"), (("note",), "󰎚"),
                        (("color",), "󰏘"), (("text", "ocr"), "󰗊"), (("ssh",), "󰣀"), (("project",), "󰉋"),
                        (("browser", "zen"), "󰖟"), (("notification",), "󰂚"), (("power",), "󰐥"),
                        (("hide", "hidden", "minimize"), "󰘸"),
                        (("full", "maxim"), "󰊓"), (("float", "tile"), "󰖲"), (("shortcut",), "󰌌")]:
        if any(w in d for w in words):
            return icon
    return "󰌌"


def load_history():
    try:
        return json.load(open(HISTORY))
    except Exception:
        return {}


def ranked(rows):
    """Frequently and recently used first, everything else in its usual order."""
    hist, now = load_history(), time.time()

    def score(r):
        h = hist.get(r[0])
        return h["count"] / (1 + (now - h["last"]) / 604800) if h else 0  # halves after a week

    return sorted(rows, key=lambda r: -score(r))  # stable: unused entries keep their order


def remember(entry_id):
    hist = load_history()
    h = hist.setdefault(entry_id, {"count": 0, "last": 0})
    h["count"] += 1
    h["last"] = time.time()
    os.makedirs(os.path.dirname(HISTORY), exist_ok=True)
    tmp = HISTORY + ".tmp"
    json.dump(hist, open(tmp, "w"))
    os.replace(tmp, HISTORY)


def line(icon, title, hint):
    hint = f'   <span alpha="45%" size="small">{html.escape(hint)}</span>' if hint else ""
    return (f'<span font_family="{ICON_FONT}" size="13pt" rise="-1pt">{icon}</span>'
            f'   {html.escape(title)}{hint}')


def main():
    rows = ranked(entries())
    if "--list" in sys.argv:
        for r in rows:
            print("\t".join(r))
        return
    menu = "\n".join(line(r[1], r[2], r[3]) for r in rows)
    pick = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-no-custom", "-format", "i", "-p", "",
         "-matching", "fuzzy", "-theme", f"{HOME}/.config/rofi/theme.rasi", "-theme-str", """
            window   { width: 560px; }
            entry    { placeholder: "Run a command..."; }
            listview { lines: 10; spacing: 2px; }
            element  { padding: 7px 12px; }
            element-icon { enabled: false; }
            element-text { font: "SF Pro Text 10.5"; }
         """],
        input=menu, capture_output=True, text=True).stdout.strip()
    if not pick.isdigit():
        return
    entry = rows[int(pick)]
    remember(entry[0])
    subprocess.Popen(["sh", "-c", entry[4]], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
