#!/usr/bin/env bash

status=$(hyprctl devices)

# Extract only the keyboard block where main: yes
block=$(echo "$status" | awk '
/Keyboard at/ {capture=1; buf=$0; next}
capture {buf=buf"\n"$0}
/main: yes/ {print buf"\n"$0; exit}
')

caps=$(echo "$block" | grep "capsLock" | awk '{print $2}')
num=$(echo "$block" | grep "numLock" | awk '{print $2}')

icons=""

# if [[ "$caps" == "yes" ]]; then
#   icons="󰪛"
# fi

if [[ "$num" == "yes" ]]; then
  if [[ "$icons" ]]; then
    icons="$icons 󰎠"
  else
    icons="󰎠"
  fi
fi

echo "$icons"
