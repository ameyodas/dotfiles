#!/usr/bin/env bash
# Power mode for Waybar (custom/power_profile): the mode's short name, with "alt" choosing the
# icon in config.jsonc (leaf / scales / speedometer). Click cycles: scripts/power-profile.sh.

mode=$(powerprofilesctl get)

case "$mode" in
power-saver) name="Eco" ;;
balanced) name="Bal" ;;
performance) name="Perf" ;;
*) name="$mode" ;;
esac
printf '{"text":"%s","alt":"%s","class":"%s","tooltip":"Power mode: %s\\nClick: next mode"}\n' "$name" "$mode" "$mode" "$name"
