#!/bin/bash
# Power mode pill for waybar (custom/power_profile), through D-Bus directly (~10 ms, where
# powerprofilesctl takes ~350 ms).
#   desk power-profile status   the pill: the mode's short name, "alt" picks the icon in config.jsonc;
#                               on Auto: "Auto" with the icon of the mode the power plan picked
#   desk power-profile [next]   click: next mode (Perf -> Bal -> Eco -> Auto -> Perf)
#   desk power-profile up       scroll up: one step more power (stops at Perf)
#   desk power-profile down     scroll down: one step less power (stops at Eco)
#   desk power-profile auto     Auto: the power plan (desk power-plan) picks from the charger:
#                               plugged in = Perf, battery = Bal, low battery = Eco and the screen at 60 Hz
# Picking a mode by hand (click, scroll) leaves Auto. A change refreshes the pill straight away (signal 11).
. "$(dirname "$(readlink -f "$0")")/../lib/desklib.sh"   # is_auto / auto_on / auto_off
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
    if is_auto power; then
        local state why
        . "${XDG_RUNTIME_DIR:-/tmp}/power-plan/state" 2>/dev/null
        long="Auto\\nNow $long${why:+ ($why)}"; name="Auto"
    fi
    hint="<span size='small' alpha='45%'>click  next   ·   scroll  more or less power</span>"
    printf '{"text":"%s","alt":"%s","class":"%s","tooltip":"<b>Power mode</b>  ·  %s\\n%s"}\n' "$name" "$mode" "$mode" "$long" "$hint"
}

current=$(busctl --system get-property "${pp[@]}" | cut -d'"' -f2)   # D-Bus directly: ~10 ms, powerprofilesctl ~350 ms
for i in "${!modes[@]}"; do [ "${modes[$i]}" = "$current" ] && idx=$i; done
idx=${idx:-1}

case "${1:-next}" in
status) status; exit 0 ;;
auto) auto_on power; pkill -RTMIN+11 -x waybar; exit 0 ;;
up)   [ "$idx" -lt 2 ] || { auto_off power; pkill -RTMIN+11 -x waybar; exit 0; }; idx=$((idx + 1)) ;;
down) [ "$idx" -gt 0 ] || { auto_off power; pkill -RTMIN+11 -x waybar; exit 0; }; idx=$((idx - 1)) ;;
*)    # next: Perf -> Bal -> Eco -> Auto -> Perf
      if is_auto power; then idx=2
      elif [ "$idx" -eq 0 ]; then auto_on power; pkill -RTMIN+11 -x waybar; exit 0
      else idx=$((idx - 1)); fi ;;
esac
busctl --system set-property "${pp[@]}" s "${modes[$idx]}" && auto_off power && pkill -RTMIN+11 -x waybar
