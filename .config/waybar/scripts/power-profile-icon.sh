#!/usr/bin/env bash
# Power mode for Waybar (custom/power_profile): the mode's short name, with "alt" choosing the
# icon in config.jsonc (leaf / half circle / rocket). Click and scroll: scripts/power-profile.sh.

# D-Bus directly: ~10 ms, where powerprofilesctl (Python) takes ~350 ms
mode=$(busctl --system get-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles \
    org.freedesktop.UPower.PowerProfiles ActiveProfile | cut -d'"' -f2)

case "$mode" in
power-saver) name="Eco" long="Power saver" ;;
balanced) name="Bal" long="Balanced" ;;
performance) name="Perf" long="Performance" ;;
*) name="$mode" long="$mode" ;;
esac
hint="<span size='small' alpha='45%'>click  next   ·   scroll  more or less power</span>"
printf '{"text":"%s","alt":"%s","class":"%s","tooltip":"<b>Power mode</b>  ·  %s\\n%s"}\n' "$name" "$mode" "$mode" "$long" "$hint"
