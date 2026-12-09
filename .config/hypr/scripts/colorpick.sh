#!/bin/bash
# Color picker (Super+C): click any pixel, its hex code is copied to the clipboard,
# and a notification shows a swatch of the color. Esc cancels.
color=$(hyprpicker -a -f hex 2>/dev/null) || exit 0
[ -n "$color" ] || exit 0
swatch="${XDG_RUNTIME_DIR:-/tmp}/colorpick-swatch.png"
magick -size 64x64 "xc:$color" "$swatch" 2>/dev/null
notify-send -a "Colour picker" -t 2500 -i "$swatch" -h string:x-canonical-private-synchronous:colorpick \
    "Color copied · $color" "Paste it anywhere with Ctrl+V"
