#!/bin/bash
# Now playing for hyprlock: "  Title · Artist", nothing when no player is playing.
command -v playerctl >/dev/null 2>&1 || exit 0
[ "$(playerctl status 2>/dev/null)" = "Playing" ] || exit 0
t=$(playerctl metadata title 2>/dev/null); a=$(playerctl metadata artist 2>/dev/null)
[ -n "$t" ] || exit 0
line="$t"; [ -n "$a" ] && line="$t · $a"
# keep it to one short line, and escape it for Pango markup
line="${line:0:70}"; line=$(printf "%s" "$line" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g')
printf '<span font_family="tabler-icons" size="13.2pt" rise="-1464">%s</span>  %s' "" "$line"
