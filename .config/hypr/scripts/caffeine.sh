#!/bin/bash
# Caffeine, three modes (swaync quick toggle cycles them; hypridle honours the inhibitors):
#   Off        normal: dim -> lock -> screen off -> sleep on battery
#   Awake      never sleeps, but the screen still dims, locks and turns off as usual
#   Always On  screen stays on: no dim, no lock, no screen off, no sleep
# Usage: caffeine.sh next | off | awake | always-on | status | waybar
# The waybar pill (custom/caffeine) shows the mode; left click = next, right click = off.
# State lives in $XDG_RUNTIME_DIR, so every boot starts in Off.

dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/caffeine"
mkdir -p "$dir"
mode_file="$dir/mode"; pid_file="$dir/pid"

current() {
    if [ -f "$pid_file" ] && kill -0 "$(cat "$pid_file")" 2>/dev/null; then cat "$mode_file" 2>/dev/null || echo off
    else echo off; fi
}

stop() { [ -f "$pid_file" ] && kill "$(cat "$pid_file")" 2>/dev/null; rm -f "$pid_file"; echo off > "$mode_file"; }

start() { # start <what> <mode>
    setsid systemd-inhibit --what="$1" --mode=block --who="Caffeine" --why="Caffeine: $2" sleep infinity >/dev/null 2>&1 < /dev/null &
    echo $! > "$pid_file"; echo "$2" > "$mode_file"
}

show() { # on-screen pop-up with the new mode (same style as the volume pop-up)
    case "$1" in
        off)       msg="Caffeine · Off";       icon="caffeine-cup-empty" ;;
        awake)     msg="Caffeine · Awake";     icon="caffeine-cup-full" ;;
        always-on) msg="Caffeine · Always on"; icon="display-brightness-symbolic" ;;
    esac
    # dynamic island if it runs, else swayosd (osd.py picks)
    "$HOME/.config/hypr/scripts/osd.py" message "$msg" "$icon" >/dev/null 2>&1 \
        || notify-send -a Caffeine -i "$icon" -t 2500 -h string:x-canonical-private-synchronous:caffeine "$msg"
}

set_mode() {
    stop
    case "$1" in
        awake)     start "sleep" awake ;;
        always-on) start "idle:sleep" always-on ;;
    esac
    show "$1"
    pkill -RTMIN+8 -x waybar 2>/dev/null   # refresh the waybar pill now
}

waybar_json() { # one line of JSON for the waybar custom module
    case "$(current)" in
        awake)     printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>  Awake","class":"awake","tooltip":"<b>Caffeine</b>  ·  Awake\\nNo sleep; the screen still dims and locks\\n<span size=\\"small\\" alpha=\\"45%%\\">click  next mode   ·   right-click  off</span>"}\n' ;;
        always-on) printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>  Always On","class":"always-on","tooltip":"<b>Caffeine</b>  ·  Always On\\nThe screen stays on, nothing sleeps\\n<span size=\\"small\\" alpha=\\"45%%\\">click  next mode   ·   right-click  off</span>"}\n' ;;
        *)         printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>","class":"off","tooltip":"<b>Caffeine</b>  ·  Off\\n<span size=\\"small\\" alpha=\\"45%%\\">click  keep the laptop awake</span>"}\n' ;;
    esac
}

case "${1:-next}" in
    status) current ;;
    waybar) waybar_json ;;
    off|awake|always-on) set_mode "$1" ;;
    next)
        case "$(current)" in
            off)   set_mode awake ;;
            awake) set_mode always-on ;;
            *)     set_mode off ;;
        esac ;;
    *) echo "usage: caffeine.sh next|off|awake|always-on|status|waybar" >&2; exit 1 ;;
esac
