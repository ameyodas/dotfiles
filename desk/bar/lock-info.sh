#!/bin/bash
# Lines for the lock screen (hyprlock.conf runs these every few seconds):
#   desk lock-info battery   icon + percentage (charging icon while plugged in); nothing without a battery
#   desk lock-info media     "  Title · Artist" of what's playing; nothing when no player is playing
ICON='<span font_family="tabler-icons" size="13.2pt" rise="-1464">%s</span>  %s'

battery() {
    local b cap st icon
    for b in /sys/class/power_supply/BAT*; do [ -r "$b/capacity" ] && break; done
    [ -r "$b/capacity" ] || return 0
    cap=$(cat "$b/capacity"); st=$(cat "$b/status")
    if [ "$st" = "Charging" ] || [ "$st" = "Full" ]; then icon=""
    elif [ "$cap" -ge 80 ]; then icon=""
    elif [ "$cap" -ge 55 ]; then icon=""
    elif [ "$cap" -ge 30 ]; then icon=""
    elif [ "$cap" -ge 10 ]; then icon=""
    else icon="＝"; fi
    # shellcheck disable=SC2059   # the format is ours
    printf "$ICON" "$icon" "$cap%"
}

media() {
    local t a line
    command -v playerctl >/dev/null 2>&1 || return 0
    [ "$(playerctl status 2>/dev/null)" = "Playing" ] || return 0
    t=$(playerctl metadata title 2>/dev/null); a=$(playerctl metadata artist 2>/dev/null)
    [ -n "$t" ] || return 0
    line="$t"; [ -n "$a" ] && line="$t · $a"
    # keep it to one short line, and escape it for Pango markup
    line="${line:0:70}"; line=$(printf "%s" "$line" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g')
    # shellcheck disable=SC2059
    printf "$ICON" "" "$line"
}

case "$1" in
    battery) battery ;;
    media) media ;;
    *) echo "usage: desk lock-info battery|media" >&2; exit 1 ;;
esac
