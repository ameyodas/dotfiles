#!/bin/bash
# Busy-system pill for waybar: hidden normally, shows only what's over the limit
# (CPU, memory or CPU temperature at 85+). Click opens the btop drop-down.
#   desk sysload            -> waybar JSON
LIMIT=85
state="${XDG_RUNTIME_DIR:-/tmp}/sysload.cpu"

# CPU %: difference between this run and the last one (first run samples 0.3 s)
read -r _ u n s i w q sq st _ < /proc/stat
total=$((u + n + s + i + w + q + sq + st)); idle=$((i + w))
if [ -f "$state" ]; then read -r ptotal pidle < "$state"
else ptotal=$total pidle=$idle; sleep 0.3; read -r _ u n s i w q sq st _ < /proc/stat
     total=$((u + n + s + i + w + q + sq + st)); idle=$((i + w)); fi
echo "$total $idle" > "$state"
dt=$((total - ptotal)); di=$((idle - pidle))
cpu=0; [ "$dt" -gt 0 ] && cpu=$(( (100 * (dt - di)) / dt ))

# memory % (what apps really use: total - available)
mem=$(awk '/^MemTotal:/ { t = $2 } /^MemAvailable:/ { a = $2 } END { printf "%d", (t - a) * 100 / t }' /proc/meminfo)

# CPU temperature: k10temp (AMD) / coretemp (Intel), else the first thermal zone
temp=""
for h in /sys/class/hwmon/hwmon*; do
    case "$(cat "$h/name" 2>/dev/null)" in k10temp|coretemp) temp=$(( $(cat "$h/temp1_input") / 1000 )); break ;; esac
done
[ -n "$temp" ] || temp=$(( $(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0) / 1000 ))

parts=()
[ "$cpu"  -ge $LIMIT ] && parts+=("<span font_family='tabler-icons' size='120%' rise='-1298'></span> ${cpu}%")
[ "$mem"  -ge $LIMIT ] && parts+=("<span font_family='tabler-icons' size='120%' rise='-1298'>𐊷</span> ${mem}%")
[ "$temp" -ge $LIMIT ] && parts+=("<span font_family='tabler-icons' size='120%' rise='-1298'></span> ${temp}°")

tip="CPU ${cpu}% · Memory ${mem}% · ${temp}°C\\nClick for btop"
if [ ${#parts[@]} -eq 0 ]; then
    printf '{"text":"","class":"idle","tooltip":"%s"}\n' "$tip"
else
    printf '{"text":"%s","class":"busy","tooltip":"%s"}\n' "${parts[*]}" "$tip"
fi
