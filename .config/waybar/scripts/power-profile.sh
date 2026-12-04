#!/usr/bin/env bash
# Power mode for Waybar (custom/power_profile).
#   power-profile.sh        click: next mode (Perf -> Bal -> Eco -> Perf)
#   power-profile.sh up     scroll up: one step more power (stops at Perf)
#   power-profile.sh down   scroll down: one step less power (stops at Eco)
# Then refreshes the pill straight away (signal 11).

modes=(power-saver balanced performance)
pp=(org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile)
current=$(busctl --system get-property "${pp[@]}" | cut -d'"' -f2)   # D-Bus directly: ~10 ms, powerprofilesctl ~350 ms
for i in "${!modes[@]}"; do [ "${modes[$i]}" = "$current" ] && idx=$i; done
idx=${idx:-1}

case "${1:-next}" in
up)   [ "$idx" -lt 2 ] || exit 0; idx=$((idx + 1)) ;;
down) [ "$idx" -gt 0 ] || exit 0; idx=$((idx - 1)) ;;
*)    idx=$(( (idx + 2) % 3 )) ;;
esac
busctl --system set-property "${pp[@]}" s "${modes[$idx]}" && pkill -RTMIN+11 -x waybar
