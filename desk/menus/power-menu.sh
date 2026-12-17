#!/bin/bash
# Power menu (waybar power button, Super+Escape): the shared short menu (desk/lib/menu-lib.sh),
# uptime as its header. Shut down, restart and log out ask first.
#
#   POWER_MENU_DRY=1 desk power-menu   -> print the chosen action instead of running it

pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
source "$(dirname "$(readlink -f "$0")")/../lib/menu-lib.sh"   # row, pick: the shared menu look

entries="$(row  'Shut down' '' '#ed5f6e')
$(row  'Restart')
$(row  'Log out')
$(row  'Suspend')
$(row  'Lock')"

# "Up 3h 12m"
uptime_text=$(awk '{ s=int($1); d=int(s/86400); h=int(s%86400/3600); m=int(s%3600/60);
    out = (d ? d "d " : "") (h ? h "h " : "") m "m"; print "Up " out }' /proc/uptime)

choice=$(printf '%s\n' "$entries" | pick "$uptime_text" quick 5)

run() { if [ -n "$POWER_MENU_DRY" ]; then echo "would run: $*"; else "$@"; fi; }

case "$choice" in
0) confirm 'Shut down? Open apps close without saving' $'\ueb0d' 'Shut down' && run systemctl poweroff ;;
1) confirm 'Restart? Open apps close without saving' $'\ueb15' 'Restart' && run systemctl reboot ;;
2) confirm 'Log out? Open apps close without saving' $'\ueba8' 'Log out' &&
       run hyprctl dispatch 'hl.dsp.exit()' ;; # Lua-config syntax ("dispatch exit" no longer works)
3) run systemctl suspend ;;
4) run sh -c 'pidof hyprlock || hyprlock' ;;
esac
