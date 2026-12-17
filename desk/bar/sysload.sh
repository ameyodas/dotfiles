#!/bin/bash
# Busy-system pill for waybar: hidden normally, shows only what's over the limit
# (CPU, memory or CPU temperature at 85+, or a disk that's nearly full).
#   desk sysload            -> waybar JSON (every 3 s; the disks are looked at once a minute)
#   desk sysload click      -> tidy when a disk is full, else the btop drop-down
#   desk sysload usage      -> what's filling the fullest disk (ncdu), on right-click
# A disk is full at [disk] percent used or with less than min_free_gb left (~/.config/desk/config.toml);
# at critical % a notification stays on screen once. Only real disks count (ext4, btrfs, xfs…),
# so network mounts (Google Drive), /boot/efi and tmpfs never do.
. "$(dirname "$(readlink -f "$0")")/../lib/desklib.sh"   # setting: ~/.config/desk/config.toml
LIMIT=85
run="${XDG_RUNTIME_DIR:-/tmp}"
state="$run/sysload.cpu"
disks="$run/sysload.disk"      # mount  used%  free bytes  full (1/0), one line per disk
hogs="$run/sysload.hogs"       # what could be cleared, measured only while a disk is full
alerted="$run/sysload.alerted" # disks already given the critical notification

any_full() { awk '$4 == 1 { f = 1 } END { exit !f }' "$disks" 2>/dev/null; }
float() {   # float CLASS TITLE COMMAND...: a centred floating kitty
    local class=$1 title=$2; shift 2
    hyprctl dispatch "hl.dsp.exec_cmd(\"kitty --class $class --title \\\"$title\\\" $*\", { float = true, size = \"monitor_w*0.6 monitor_h*0.7\", center = true })" >/dev/null
}
gb() { awk -v b="$1" 'BEGIN { g = b / 1e9; printf (g < 10 ? "%.1f GB" : "%d GB"), g }'; }

case "$1" in
    click)
        if any_full; then float kitty-tidy "Tidy" --hold "$DESK" tidy; else exec desk system-monitor; fi
        exit 0 ;;
    usage)
        mnt=$(sort -k2 -n -r "$disks" 2>/dev/null | awk 'NR == 1 { print $1 }')
        float kitty-ncdu "Disk usage" ncdu -x "${mnt:-/}"
        exit 0 ;;
esac

# the disks: refreshed when the last look is a minute old
check_disks() {
    local pct min crit ignore mnt used free full
    pct=$(setting disk percent 90); min=$(setting disk min_free_gb 10)
    crit=$(setting disk critical 97); ignore=" $(setting disk ignore '') "
    timeout 5 df -l -B1 --output=target,pcent,avail -t ext4 -t ext3 -t btrfs -t xfs -t f2fs -t zfs 2>/dev/null |
        tail -n +2 | while read -r mnt used free; do
            used=${used%\%}
            case "$ignore" in *" $mnt "*) continue ;; esac
            full=0
            if [ "$used" -ge "$pct" ] || [ "$free" -lt $((min * 1000000000)) ]; then full=1; fi
            echo "$mnt $used $free $full"
        done > "$disks.$$" && mv "$disks.$$" "$disks"
    # critical: one notification per disk until it drops back below
    touch "$alerted"
    while read -r mnt used free full; do
        if [ "$used" -ge "$crit" ]; then
            grep -qxF "$mnt" "$alerted" && continue
            echo "$mnt" >> "$alerted"
            notify-send -a Desktop -i drive-harddisk -u critical "Disk almost full" \
                "$mnt is $used% full, $(gb "$free") left. Click the amber pill on the bar to clean up."
        else
            sed -i "\\|^$mnt\$|d" "$alerted"
        fi
    done < "$disks"
    # what could be cleared (for the tooltip): measured in the background, at most hourly, only when needed
    if any_full && { [ ! -f "$hogs" ] || (( EPOCHSECONDS - $(stat -c %Y "$hogs") >= 3600 )); }; then
        touch "$hogs"
        setsid -f bash -c '
            size() { nice timeout 60 du -sb "$1" 2>/dev/null | cut -f1; }
            line=""
            for spec in "Package cache:/var/cache/pacman/pkg" "App caches:$HOME/.cache" "Trash:$HOME/.local/share/Trash"; do
                b=$(size "${spec#*:}"); [ -n "$b" ] && [ "$b" -ge 100000000 ] || continue
                line+="${line:+ · }${spec%%:*} $(awk -v b="$b" "BEGIN { printf \"%.1f GB\", b / 1e9 }")"
            done
            j=$(journalctl --disk-usage 2>/dev/null | grep -o "[0-9.]*[KMGT]" | head -1)
            [ -n "$j" ] && line+="${line:+ · }Logs ${j%?} ${j: -1}B"
            echo "$line" > "$1"' _ "$hogs" >/dev/null 2>&1
    fi
}
if [ ! -f "$disks" ] || (( EPOCHSECONDS - $(stat -c %Y "$disks") >= 60 )); then check_disks; fi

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

# a full disk: the database icon (, decoded by waybar's JSON) and how full; "data" for /mnt/data
disk_tip="" full=0
while read -r mnt used free f; do
    name=$mnt; [ "$mnt" = / ] || name=${mnt##*/}
    disk_tip+="${disk_tip:+ · }$name $(gb "$free") free"
    if [ "$f" = 1 ]; then
        full=1
        parts+=("<span font_family='tabler-icons' size='120%' rise='-1298'>\\uea88</span> $name ${used}%")
    fi
done < "$disks"

tip="CPU ${cpu}% · Memory ${mem}% · ${temp}°C\\nDisks: ${disk_tip:-?}"
if [ "$full" = 1 ]; then
    h=$(cat "$hogs" 2>/dev/null)
    [ -n "$h" ] && tip+="\\nClearable: $h"
    tip+="\\n<span size='small' alpha='45%'>click  clean up (tidy)   ·   right-click  what's using it</span>"
else
    tip+="\\n<span size='small' alpha='45%'>click  btop   ·   right-click  disk usage</span>"
fi
if [ ${#parts[@]} -eq 0 ]; then
    printf '{"text":"","class":"idle","tooltip":"%s"}\n' "$tip"
else
    printf '{"text":"%s","class":"busy","tooltip":"%s"}\n' "${parts[*]}" "$tip"
fi
