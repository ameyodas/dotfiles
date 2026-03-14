#!/bin/bash

entries="⏻  Shutdown
    Reboot
󰒲    Suspend
󰍃    Logout"

selected=$(echo -e "$entries" | wofi --width 250 --height 210 --no-search --dmenu --cache-file /dev/null | awk '{print tolower($2)}')

case $selected in
shutdown) poweroff ;;
reboot) reboot ;;
suspend) systemctl suspend ;;
logout) hyprctl dispatch exit ;;
esac
