#!/bin/bash

# Modern, Minimal Nerd Font Icons
#   (Power) | 󰑓  (Refresh) | 󰒲  (Moon) | 󰗼  (Logout)
entries="  Shutdown\n󰑓  Reboot\n󰒲  Suspend\n󰗼  Logout"

# Using -theme-str to keep the main theme clean
# Added 'fixed-columns: true' to keep the width stable
selected=$(echo -e "$entries" | rofi -dmenu -i \
  -theme-str 'inputbar { enabled: false; } window { width: 280px; } listview { lines: 4; }' \
  -theme ~/.config/rofi/theme.rasi | awk '{print tolower($2)}')

case $selected in
shutdown) poweroff ;;
reboot) reboot ;;
suspend) systemctl suspend ;;
logout) hyprctl dispatch exit ;;
esac
