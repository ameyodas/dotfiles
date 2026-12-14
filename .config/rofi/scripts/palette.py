#!/usr/bin/env python3
# Command palette (Spotlight's ">" actions): one searchable list of everything this setup can do.
#   - toggles and actions that have no key (night light, do not disturb, blur, gaps, random
#     wallpaper, power profile, restart the bar, ...), showing their current state
#   - every keybind (live from Hyprland, via binds.py), with its key, run exactly as pressing the key would
#     (through hypr/modules/palette.lua)
# Things you run often float to the top (history in ~/.cache/palette/history.json).
# Fuzzy search: "nl" finds Night light, "rw" Random wallpaper.
#   palette.py           open it
#   palette.py --list    print the entries instead (id, title, state/key, command)
# Spotlight (hypr/scripts/spotlight.py, ">") reads the list it keeps (--refresh) and runs entries
# through run_entry(). Run by rofi as a script mode (ROFI_RETV set), it prints the list for rofi.
import difflib, glob, html, json, os, re, shlex, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import binds  # noqa: E402

HOME = os.path.expanduser("~")
HYPR = f"{HOME}/.config/hypr/scripts"
ROFI = f"{HOME}/.config/rofi/scripts"
HISTORY = f"{HOME}/.cache/palette/history.json"
LISTED = f"{HOME}/.cache/palette/listed.json"   # what the Actions tab last showed: id -> entry
SHOWN = f"{HOME}/.cache/palette/shown.txt"      # ...and the rows as rofi got them (printed at once next time)
ICON_FONT = "tabler-icons"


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


# things you can ask the Pallas cat (the manul package, ~/dev/personal/manul) to do, by voice or here: "Polash, come here"
CAT_COMMANDS = [("come", "come here"), ("treat", "have a treat"), ("play", "play chase"), ("nap", "take a nap"),
                ("wakeup", "wake up"), ("pet", "pet"), ("moth", "here's a moth")]
CAT_SAYS = {"come": "come here over", "treat": "treat fish food feed snack eat hungry dinner",
            "play": "play chase game laser", "nap": "nap sleep rest", "wakeup": "wake up wakeup",
            "pet": "pet stroke good", "moth": "moth bug hunt fly"}


def cat_name():
    try:
        return json.load(open(os.path.expanduser("~/.config/manul/settings.json"))).get("name", "").strip()
    except (OSError, ValueError):
        return ""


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
        "island": lambda: sh(f"{HYPR}/island.sh status") == "on",
        "corners": lambda: sh("systemctl --user is-active hot-corners.service") == "active",
        "sounds": lambda: sh(f"{HYPR}/sound.sh status") == "on",
        "manul": lambda: sh("systemctl --user is-active manul.service") == "active",
        "sound_theme": lambda: sh(f"{HYPR}/sound.sh theme"),
    }
    with ThreadPoolExecutor(len(queries)) as pool:
        futures = {k: pool.submit(f) for k, f in queries.items()}
        st = {k: f.result() for k, f in futures.items()}
    profile = (st["profile"] or [""])[0].replace("-", " ")

    # (id, icon, title, state or key, command)
    rows = [
        ("nightlight", "", "Night light", on_off(st["night"]), f"{HYPR}/nightlight.sh"),
        ("dnd", "", "Do not disturb", on_off(st["dnd"]), "swaync-client -d -sw"),
        ("caffeine", "", "Caffeine (next mode)", st["caffeine"].replace("-", " "), f"{HYPR}/caffeine.sh next"),
        ("caffeine-off", "", "Caffeine off", "", f"{HYPR}/caffeine.sh off"),
        ("profile", "", "Power profile (next)", profile, f"{HOME}/.config/waybar/scripts/power-profile.sh"),
        ("bluetooth", "", "Bluetooth", on_off(st["bt"]),
         "sh -c 'if bluetoothctl show | grep -q \"Powered: yes\"; then bluetoothctl power off; else bluetoothctl power on; fi'"),
        ("wifi", "", "Wi-Fi networks", "", f"{ROFI}/wifi.sh"),
        ("wallpaper-random", "", "Random wallpaper", "", f"{HYPR}/wallpaper-picker.py --random"),
        ("blur", "", "Blur", on_off(st["blur"]),
         lua('require("modules.palette").toggle("blur")')),
        ("animations", "", "Animations", on_off(st["anim"]),
         lua('require("modules.palette").toggle("animations")')),
        ("gaps", "", "Gaps between windows", on_off(st["gaps"] != "0"),
         lua('require("modules.palette").toggle("gaps")')),
        ("dim", "", "Dim other windows", on_off(st["dim"]),
         lua('require("modules.palette").toggle("dim")')),
        ("island", "﫢", "Dynamic island", on_off(st["island"]), f"{HYPR}/island.sh toggle"),
        # off stays off after a restart. Not `systemctl disable`: that also deletes the unit's
        # symlink into the dotfiles repo, so only the autostart link is removed.
        ("corners", "", "Hot corners", on_off(st["corners"]),
         "sh -c 'if systemctl --user is-active -q hot-corners.service; then systemctl --user stop hot-corners.service;"
         " rm -f ~/.config/systemd/user/graphical-session.target.wants/hot-corners.service;"
         " else systemctl --user enable --now hot-corners.service; fi'"),
        ("manul", "", "Pallas cat (desktop pet)", on_off(st["manul"]),
         "sh -c 'if systemctl --user is-active -q manul.service; then systemctl --user stop manul.service;"
         " rm -f ~/.config/systemd/user/graphical-session.target.wants/manul.service;"
         " else systemctl --user enable --now manul.service; fi'"),
        ("manul-settings", "", "Pallas cat settings", "", f"{HOME}/.local/bin/manul settings"),
    ]
    cat = cat_name()
    rows += [(f"manul-{cmd}", "", f"{cat or 'Cat'}: {title}", "", f"{HOME}/.local/bin/manul {cmd}")
             for cmd, title in CAT_COMMANDS]
    rows += [
        ("sounds", "", "System sounds", on_off(st["sounds"]), f"{HYPR}/sound.sh toggle"),
        ("sound-theme", "", "Sound theme (next)", st["sound_theme"], f"{HYPR}/sound.sh theme next"),
        ("phone", "", "Phone (KDE Connect)", "", f"{ROFI}/phone.sh"),
        ("dotfiles", "", "Edit dotfiles", "", f"kitty --directory {os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '../../..'))} nvim ."),
        ("reload", "", "Reload Hyprland", "", "hyprctl reload"),
        ("waybar", "", "Restart the bar", "", "systemctl --user restart waybar.service"),
        ("suspend", "", "Suspend", "", "systemctl suspend"),
        ("logout", "", "Log out", "", lua("hl.dsp.exit()")),
        ("reboot", "", "Restart", "", "systemctl reboot"),
        ("poweroff", "", "Shut down", "", "systemctl poweroff"),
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
    for words, icon in [(("monitor", "btop", "widget"), ""), (("terminal", "drop-down"), ""), (("close",), ""), (("lock",), ""),
                        (("screenshot",), ""), (("recording",), ""), (("clipboard",), ""),
                        (("wallpaper",), ""), (("launcher",), ""), (("file",), ""),
                        (("music", "play"), ""), (("volume", "mute"), ""), (("brightness",), ""),
                        (("workspace", "overview"), ""), (("focus",), ""), (("note",), ""),
                        (("color",), ""), (("text", "ocr"), ""), (("ssh",), ""), (("project",), "羅"),
                        (("browser", "zen"), ""), (("notification",), ""), (("power",), ""),
                        (("hide", "hidden", "minimize"), ""),
                        (("full", "maxim"), ""), (("float", "tile"), ""), (("shortcut",), "")]:
        if any(w in d for w in words):
            return icon
    return ""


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
    return (f'<span font_family="{ICON_FONT}" size="13.2pt" rise="-1464">{icon}</span>'
            f'   {html.escape(title)}{hint}')


def run_entry(entry):
    remember(entry[0])
    subprocess.Popen(["sh", "-c", entry[4]], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# Shut down, restart and log out close your apps: picking one asks first (the power menu does too)
CONFIRM = {"poweroff": "Shut down? Open apps close without saving",
           "reboot": "Restart? Open apps close without saving",
           "logout": "Log out? Open apps close without saving"}
I_CANCEL = "\ueb55"   # Tabler x


def dmenu(rows_markup, mesg=None, lines=10, placeholder="Search actions…"):
    """Index picked in a rofi list (None when cancelled). The message line sits above the box."""
    pick = subprocess.run(
        ["rofi", "-dmenu", "-i", "-markup-rows", "-no-custom", "-format", "i", "-p", "",
         "-matching", "fuzzy", "-theme", f"{HOME}/.config/rofi/theme.rasi", "-theme-str", f"""
            mainbox  {{ children: [ message, inputbar, listview ]; }}
            entry    {{ placeholder: "{placeholder}"; }}
            listview {{ lines: {lines}; }}
            element-icon {{ enabled: false; }}
         """] + (["-mesg", html.escape(mesg)] if mesg else []),
        input="\n".join(rows_markup), capture_output=True, text=True).stdout.strip()
    return int(pick) if pick.isdigit() else None


def show(rows, mesg=None):
    i = dmenu([line(r[1], r[2], r[3]) for r in rows], mesg)
    if i is None:
        return
    r = rows[i]
    if r[0] in CONFIRM and dmenu([line(r[1], r[2], ""), line(I_CANCEL, "Cancel", "")], CONFIRM[r[0]], 2,
                                 "") != 0:
        return
    run_entry(r)


# ── voice commands (hold Super+G, hypr/scripts/voice.sh): spoken text -> the best entry ──
NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
           "eight": "8", "nine": "9", "ten": "10"}
HEARD_AS = {"to": "2", "too": "2", "for": "4", "won": "1", "ate": "8"}   # "workspace to" = 2
FILLER = set("please can could would you i want to like the a an my me now for of and hey just "
             "turn switch toggle set put make it this that be is take show open get go give what whats "
             "s some with".split())
ON, OFF = {"on", "enable", "start", "activate"}, {"off", "disable", "stop", "deactivate", "end"}
# extra words people say for an entry (by id)
SAYS = {
    "nightlight": "night light nightlight warm blue filter eyes evening",
    "dnd": "do not disturb dnd quiet silence silent notifications focus",
    "caffeine": "caffeine awake coffee keep screen", "caffeine-off": "caffeine",
    "profile": "power profile performance saver balanced battery mode",
    "bluetooth": "bluetooth bt", "wifi": "wifi wi-fi network networks internet",
    "wallpaper-random": "wallpaper background random new next change shuffle",
    "blur": "blur glass frosted", "animations": "animations animation motion",
    "gaps": "gaps gap spacing", "dim": "dim dimming inactive",
    "island": "dynamic island", "corners": "hot corners corner", "manul": "pallas cat manul pet desktop creature kitten", "manul-settings": "cat settings pallas manul", "sounds": "sounds sound system audio effects",
    "sound-theme": "sound theme", "phone": "phone kde connect mobile", "dotfiles": "dotfiles config configuration",
    "reload": "reload hyprland config", "waybar": "bar waybar restart",
    "suspend": "suspend sleep", "logout": "log out logout sign out",
    "reboot": "restart reboot", "poweroff": "shut down shutdown power off computer",
}
DANGER = {"suspend", "logout", "reboot", "poweroff"}   # always asks first


def words(s):
    s = re.sub(r"[^\w\s+-]", " ", s.lower().replace("wi-fi", "wifi"))
    return [NUMBERS.get(w, w) for w in s.split()]


def similar(a, b):
    # same word, a plural/-ing of it ("animation"/"animations"), or a near-miss from the transcript
    return a == b or (min(len(a), len(b)) > 3 and abs(len(a) - len(b)) <= 3
                      and (a.startswith(b) or b.startswith(a))) \
        or difflib.SequenceMatcher(None, a, b).ratio() >= 0.84


def says(row_id):
    if row_id.startswith("manul-") and row_id[6:] in CAT_SAYS:   # its name, "cat", and the command's words
        return f"{cat_name()} cat kitty pallas manul {CAT_SAYS[row_id[6:]]}"
    return SAYS.get(row_id, "")


def voice_score(row, q):
    vocab = set(words(row[2] + " " + row[0].replace("-", " ").replace("key:", "") + " " + says(row[0])))
    if not q:
        return 0
    hit = sum(1 for w in q if any(similar(w, v) for v in vocab))
    # tie-break: how much of the title you said ("terminal" -> Terminal over Drop-down terminal)
    title = [w for w in words(row[2]) if w not in FILLER]
    cover = sum(1 for t in title if any(similar(t, w) for w in q)) / max(len(title), 1)
    return hit / len(q) + 0.3 * cover


def apps():
    """Desktop apps: (name, desktop file id)."""
    out = {}
    dirs = [f"{HOME}/.local/share/applications", "/usr/share/applications",
            f"{HOME}/.local/share/flatpak/exports/share/applications", "/var/lib/flatpak/exports/share/applications"]
    for d in dirs:
        for f in glob.glob(f"{d}/*.desktop"):
            name, hidden = None, False
            for ln in open(f, errors="replace"):
                if ln.startswith("[") and ln.strip() != "[Desktop Entry]" and name:
                    break
                if ln.startswith("Name="):
                    name = name or ln[5:].strip()
                elif ln.strip() in ("NoDisplay=true", "Hidden=true"):
                    hidden = True
            if name and not hidden:
                out.setdefault(name.lower(), os.path.basename(f)[:-8])
    return out


def popup(msg, icon="object-select-symbolic"):
    subprocess.Popen([f"{HYPR}/osd.py", "message", msg, icon], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def voice(text):
    said = words(text)
    q = [w for w in said if w not in FILLER and w not in ON | OFF]
    want = True if ON & set(said) else False if OFF & set(said) else None

    # "workspace 3", "go to workspace three"
    m = re.search(r"\bworkspace (\d+|to|too|for|won|ate)\b", " ".join(said))
    if m and 1 <= int(HEARD_AS.get(m.group(1), m.group(1))) <= 10:
        n = HEARD_AS.get(m.group(1), m.group(1))
        subprocess.Popen(["hyprctl", "dispatch", f'require("modules.palette").run("SUPER + {int(n) % 10}")'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return popup(f"Workspace {n}")

    rows = entries()
    # "cat off": saying on/off points at something with an on/off state (the cat, not its settings)
    scored = sorted(((voice_score(r, q) + (0.2 if want is not None and r[3] in ("on", "off") else 0), r)
                     for r in rows), key=lambda x: -x[0])
    best_score, best = scored[0]
    family = best[0].split("-")[0]                       # caffeine / caffeine-off count as one
    second = next((s for s, r in scored[1:] if r[0].split("-")[0] != family), 0)

    # "open firefox" / "launch spotify": a desktop app, when no palette entry fits better
    m = re.match(r"^(open|launch|start|run)\s+(.+)$", " ".join(words(text)))
    if m and best_score < 1:
        names = apps()
        name = difflib.get_close_matches(m.group(2), list(names), n=1, cutoff=0.6) \
            or [n for n in names if m.group(2) in n][:1]
        if name:
            subprocess.Popen(["gtk-launch", names[name[0]]], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return popup(f"Opening {name[0].title()}", "system-run-symbolic")

    if want is False and best[0] == "caffeine":
        best = next(r for r in rows if r[0] == "caffeine-off")
    sure = best_score >= 0.85 and best_score - second >= 0.15
    if sure and best[0] not in DANGER:
        if want is not None and best[3] in ("on", "off") and (best[3] == "on") == want:
            return popup(f"{best[2]} is already {best[3]}", "dialog-information-symbolic")
        run_entry(best)
        return popup(best[2] + (f" · {'Off' if best[3] == 'on' else 'On'}" if best[3] in ("on", "off") else ""))
    # not sure (or something drastic): the palette, best guesses first, Enter runs the top one
    show([r for _, r in scored], mesg=f"Heard: “{text.strip()}”")


def rofi_mode():
    """Spotlight's Actions tab: list the entries for rofi, or run the one picked."""
    info = os.environ.get("ROFI_INFO", "")
    if os.environ.get("ROFI_RETV") == "1" and info != "cancel":
        try:
            entry = json.load(open(LISTED)).get(info.removeprefix("yes:"))
        except (OSError, ValueError):
            entry = None
        if entry and entry[0] in CONFIRM and not info.startswith("yes:"):
            # ask first, in the same list: the action again, or Cancel (back to all actions)
            print("\n".join(["\0prompt\x1fActions", "\0markup-rows\x1ftrue", "\0no-custom\x1ftrue",
                             f"\0message\x1f{CONFIRM[entry[0]]}",
                             f"{line(entry[1], entry[2], '')}\0info\x1fyes:{entry[0]}",
                             f"{line(I_CANCEL, 'Cancel', '')}\0info\x1fcancel"]))
            return
        if entry:
            remember(entry[0])
            # rofi is still open while this runs, and a second rofi (a menu the action opens) would
            # refuse to start: wait for it to close first
            wait = "for i in $(seq 60); do pidof -q rofi || break; sleep 0.03; done; "
            # once it has run, refresh the kept list, so a toggle shows its new state next time
            subprocess.Popen(["sh", "-c", wait + entry[4] + f"; sleep 0.5; {sys.executable} {os.path.abspath(__file__)} --refresh"],
                             start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    # rofi builds every tab when Spotlight opens, so this must be instant: print the list from last
    # time, and work out the current one (14 state checks, ~0.3 s) in the background for next time
    try:
        print(open(SHOWN).read(), end="")
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--refresh"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print(refresh(), end="")


def refresh():
    """Work out the Actions list (states, binds, ranking) and keep it for the next open."""
    rows = ranked(entries())
    out = ["\0prompt\x1fActions", "\0markup-rows\x1ftrue", "\0no-custom\x1ftrue"]
    out += [f"{line(r[1], r[2], r[3])}\0info\x1f{r[0]}" for r in rows]
    text = "\n".join(out) + "\n"
    os.makedirs(os.path.dirname(LISTED), exist_ok=True)
    for path, data in ((LISTED, json.dumps({r[0]: list(r) for r in rows})), (SHOWN, text)):
        with open(path + ".tmp", "w") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    return text


def main():
    if "--refresh" in sys.argv:
        refresh()
        return
    if "ROFI_RETV" in os.environ:
        return rofi_mode()
    if "--voice" in sys.argv:
        text = " ".join(a for a in sys.argv[1:] if a != "--voice")
        return voice(text) if text.strip() else popup("Didn't catch that", "dialog-warning-symbolic")
    rows = ranked(entries())
    if "--list" in sys.argv:
        for r in rows:
            print("\t".join(r))
        return
    show(rows)


if __name__ == "__main__":
    main()
