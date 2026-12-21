#!/bin/bash
# Num Lock and Caps Lock back for the focused app after Hyprland pressed keys for us (send_shortcut:
# pasting, the mouse's back/forward buttons). send_shortcut tells the app only the shortcut's own
# modifiers, so the locks read as off, and when the window already had focus nothing sends the real
# state again: the number pad types arrows until you toggle Num Lock.
# Hyprland sends the full state only when the layout actually changes, so this steps to the next layout
# and back; hyprland.lua lists a single layout twice so there always is a next one. Run it right after
# the send_shortcut.
# The keyboard by name: "current" means the last one that sent keys, which is send_shortcut's own.
IFS=$'\t' read -r kbd n < <(hyprctl devices -j |
    jq -r '[.keyboards[] | select(.main)][0] | [.name, (.layout // "us" | split(",") | length)] | @tsv')
[ -n "$kbd" ] && [ "${n:-1}" -ge 2 ] || exit 0
hyprctl switchxkblayout "$kbd" next >/dev/null
hyprctl switchxkblayout "$kbd" prev >/dev/null
