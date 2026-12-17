#!/bin/bash
# Power mode pill for waybar (custom/power_profile), through D-Bus directly (~10 ms, where
# powerprofilesctl takes ~350 ms).
#   desk power-profile status   the pill: the mode's short name, "alt" picks the icon in config.jsonc
#   desk power-profile [next]   click: next mode (Perf -> Bal -> Eco -> Perf)
#   desk power-profile up       scroll up: one step more power (stops at Perf)
#   desk power-profile down     scroll down: one step less power (stops at Eco)
# A change refreshes the pill straight away (signal 11).
modes=(power-saver balanced performance)
pp=(org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile)

status() {
    mode=$(busctl --system get-property "${pp[@]}" | cut -d'"' -f2)
    case "$mode" in
    power-saver) name="Eco" long="Power saver" ;;
    balanced) name="Bal" long="Balanced" ;;
    performance) name="Perf" long="Performance" ;;
    *) name="$mode" long="$mode" ;;
    esac
    hint="<span size='small' alpha='45%'>click  next   ·   scroll  more or less power</span>"
    printf '{"text":"%s","alt":"%s","class":"%s","tooltip":"<b>Power mode</b>  ·  %s\\n%s"}\n' "$name" "$mode" "$mode" "$long" "$hint"
}

current=$(busctl --system get-property "${pp[@]}" | cut -d'"' -f2)   # D-Bus directly: ~10 ms, powerprofilesctl ~350 ms
for i in "${!modes[@]}"; do [ "${modes[$i]}" = "$current" ] && idx=$i; done
idx=${idx:-1}

case "${1:-next}" in
status) status; exit 0 ;;
up)   [ "$idx" -lt 2 ] || exit 0; idx=$((idx + 1)) ;;
down) [ "$idx" -gt 0 ] || exit 0; idx=$((idx - 1)) ;;
*)    idx=$(( (idx + 2) % 3 )) ;;
esac
busctl --system set-property "${pp[@]}" s "${modes[$idx]}" && pkill -RTMIN+11 -x waybar
