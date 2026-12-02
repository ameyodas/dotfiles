#!/bin/bash
# Shortcut viewer (Super+/). Two ways to show the Hyprland binds:
#   ui    the keyboard window: a keyboard in your layout with each shortcut on its key, where
#         shortcuts can also be added, changed, turned off and deleted (hypr/scripts/keybinds-ui.py)
#   rofi  a searchable list (read-only)
# Pick one here, or pass it once:  keybinds.sh rofi
VIEWER="ui"

mode="${1:-$VIEWER}"

if [ "$mode" = "ui" ] && [ -x ~/.config/hypr/scripts/keybinds-ui.py ]; then
    exec ~/.config/hypr/scripts/keybinds-ui.py
fi

# rofi: one row per bind, read live from Hyprland (binds.py); descriptions come from each bind
python3 -I "$(dirname "$0")/binds.py" |
rofi -dmenu -i -markup-rows -no-custom -p "" -matching fuzzy \
    -theme ~/.config/rofi/theme.rasi \
    -theme-str '
        window   { width: 620px; }
        entry    { placeholder: "Search shortcuts..."; }
        listview { lines: 12; spacing: 2px; }
        element  { padding: 7px 12px; }
        element-icon { enabled: false; }
        element-text { font: "SF Pro Text 10"; }
    ' >/dev/null
