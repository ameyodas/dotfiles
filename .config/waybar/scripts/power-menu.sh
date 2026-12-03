#!/bin/bash
# Power menu (waybar power button). Rofi, using the launcher's theme (theme.rasi) so it
# matches everything else: SF Pro labels, Material Design line icons from the Nerd Font
# (in a fixed-width face so every label starts at the same x), uptime as a quiet header.
#
#   POWER_MENU_DRY=1 power-menu.sh   -> print the chosen action instead of running it

ICON_FONT="JetBrainsMono Nerd Font Mono"

row() { # row <glyph> <label> [icon colour]
    local color=""
    [ -n "$3" ] && color=" foreground=\"$3\""
    printf '<span font_family="%s" size="15pt" rise="-1pt"%s>%s</span>   %s\n' "$ICON_FONT" "$color" "$1" "$2"
}

entries="$(row 󰐥 'Shut Down' '#ed5f6e')
$(row 󰜉 'Restart')
$(row 󰍃 'Log Out')
$(row 󰤄 'Suspend')
$(row 󰍁 'Lock')"

# "Up 3h 12m"
uptime_text=$(awk '{ s=int($1); d=int(s/86400); h=int(s%86400/3600); m=int(s%3600/60);
    out = (d ? d "d " : "") (h ? h "h " : "") m "m"; print "Up " out }' /proc/uptime)

choice=$(printf '%s\n' "$entries" | rofi -dmenu -i -no-custom -markup-rows -format i \
    -mesg "$uptime_text" \
    -theme ~/.config/rofi/theme.rasi \
    -theme-str '
        window   { width: 280px; }
        mainbox  { children: [ message, listview ]; spacing: 2px; padding: 10px; }
        message  { padding: 4px 14px 8px 14px; background-color: transparent; border: 0; }
        textbox  { font: "SF Pro Text 10"; text-color: rgba(255, 255, 255, 0.5); background-color: transparent; }
        listview { lines: 5; spacing: 2px; margin: 0; }
        element  { padding: 9px 14px; border-radius: 12px; }
        element-icon { enabled: false; }
        element-text { font: "SF Pro Text 11"; vertical-align: 0.5; }
    ')

run() { if [ -n "$POWER_MENU_DRY" ]; then echo "would run: $*"; else "$@"; fi; }

case "$choice" in
0) run systemctl poweroff ;;
1) run systemctl reboot ;;
2) run hyprctl dispatch 'hl.dsp.exit()' ;; # Lua-config syntax ("dispatch exit" no longer works)
3) run systemctl suspend ;;
4) run sh -c 'pidof hyprlock || hyprlock' ;;
esac
