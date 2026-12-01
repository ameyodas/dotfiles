#!/bin/bash
# Shortcut cheat sheet (Super+/): a searchable list of the Hyprland binds, read from
# binds.lua every time it opens so it never goes stale. Descriptions come from the
# "-- comment" after each bind, or from its command when there is no comment (binds.py).

python3 -I "$(dirname "$0")/binds.py" "$HOME/.config/hypr/modules/binds.lua" |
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
