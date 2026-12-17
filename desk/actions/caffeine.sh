#!/bin/bash
# Caffeine, three modes and Auto (swaync quick toggle cycles them; hypridle honours the inhibitors):
#   Off        normal: dim -> lock -> screen off -> sleep on battery
#   Awake      never sleeps, but the screen still dims, locks and turns off as usual
#   Always On  screen stays on: no dim, no lock, no screen off, no sleep
#   Auto       the power plan (desk power-plan) picks: plugged in = Awake and it locks ten minutes
#              later, on battery = Off ([power_plan] in ~/.config/desk/config.toml)
# Usage: desk caffeine next | off | awake | always-on | auto | status | waybar
#        desk caffeine MODE plan   how the power plan sets it (no pop-up, stays on Auto)
# The waybar pill (custom/caffeine) shows the mode; left click = next, right click = off.
# The mode lives in $XDG_RUNTIME_DIR, so every boot starts in Off, or in Auto if that was picked.
. "$(dirname "$(readlink -f "$0")")/../lib/desklib.sh"   # is_auto / auto_on / auto_off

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
        auto)      msg="Caffeine · Auto";      icon="caffeine-cup-full" ;;
    esac
    # dynamic island if it runs, else swayosd (osd.py picks)
    desk osd message "$msg" "$icon" >/dev/null 2>&1 \
        || notify-send -a Caffeine -i "$icon" -t 2500 -h string:x-canonical-private-synchronous:caffeine "$msg"
}

set_mode() { # set_mode MODE [plan]
    stop
    case "$1" in
        awake)     start "sleep" awake ;;
        always-on) start "idle:sleep" always-on ;;
    esac
    [ "$2" = plan ] || show "$1"
    pkill -RTMIN+8 -x waybar 2>/dev/null   # refresh the waybar pill now
}

waybar_json() { # one line of JSON for the waybar custom module
    if is_auto caffeine; then   # the cup (\uef0e, decoded by waybar's JSON), "Auto", and what it's doing now
        local state why mode
        . "${XDG_RUNTIME_DIR:-/tmp}/power-plan/state" 2>/dev/null
        case "$(current)" in awake) mode="Awake" ;; always-on) mode="Always On" ;; *) mode="Off" ;; esac
        printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\">\\uef0e</span>  Auto","class":"auto","tooltip":"<b>Caffeine</b>  ·  Auto\\nNow %s%s\\n<span size=\\"small\\" alpha=\\"45%%\\">click  next mode   ·   right-click  off</span>"}\n' \
            "$mode" "${why:+ ($why)}"
        return
    fi
    case "$(current)" in
        awake)     printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>  Awake","class":"awake","tooltip":"<b>Caffeine</b>  ·  Awake\\nNo sleep; the screen still dims and locks\\n<span size=\\"small\\" alpha=\\"45%%\\">click  next mode   ·   right-click  off</span>"}\n' ;;
        always-on) printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>  Always On","class":"always-on","tooltip":"<b>Caffeine</b>  ·  Always On\\nThe screen stays on, nothing sleeps\\n<span size=\\"small\\" alpha=\\"45%%\\">click  next mode   ·   right-click  off</span>"}\n' ;;
        *)         printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span>","class":"off","tooltip":"<b>Caffeine</b>  ·  Off\\n<span size=\\"small\\" alpha=\\"45%%\\">click  keep the laptop awake</span>"}\n' ;;
    esac
}

case "${1:-next}" in
    status) if is_auto caffeine; then echo auto; else current; fi ;;
    waybar) waybar_json ;;
    off|awake|always-on)
        set_mode "$1" "$2"
        [ "$2" = plan ] || auto_off caffeine ;;   # picked by hand: the plan leaves it alone
    auto) auto_on caffeine; show auto; pkill -RTMIN+8 -x waybar ;;
    next)   # Off -> Awake -> Always On -> Auto -> Off
        if is_auto caffeine; then set_mode off; auto_off caffeine
        else
            case "$(current)" in
                off)   set_mode awake; auto_off caffeine ;;
                awake) set_mode always-on; auto_off caffeine ;;
                *)     auto_on caffeine; show auto; pkill -RTMIN+8 -x waybar ;;
            esac
        fi ;;
    *) echo "usage: caffeine.sh next|off|awake|always-on|auto|status|waybar" >&2; exit 1 ;;
esac
