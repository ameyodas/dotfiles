#!/bin/sh
# Battery line for hyprlock: icon + percentage (charging icon while plugged in).
for b in /sys/class/power_supply/BAT*; do [ -r "$b/capacity" ] && break; done
[ -r "$b/capacity" ] || exit 0
cap=$(cat "$b/capacity"); st=$(cat "$b/status")
if [ "$st" = "Charging" ] || [ "$st" = "Full" ]; then icon=""
elif [ "$cap" -ge 90 ]; then icon=""
elif [ "$cap" -ge 70 ]; then icon=""
elif [ "$cap" -ge 50 ]; then icon=""
elif [ "$cap" -ge 30 ]; then icon=""
elif [ "$cap" -ge 15 ]; then icon=""
else icon="＝"; fi
printf '<span font_family="tabler-icons" size="13.2pt" rise="-1464">%s</span>  %s%%' "$icon" "$cap"
