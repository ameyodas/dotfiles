#!/usr/bin/env bash
# Notification bell for Waybar (custom/notification): swaync's live state, with a short tooltip
# (how many are waiting, Do Not Disturb) and the same hint line as the rest of the bar.
exec swaync-client -swb | jq --unbuffered -c '
    (.text | tonumber? // 0) as $n |
    .tooltip = "<b>Notifications</b>  ·  "
        + (if $n == 0 then "none" else "\($n) waiting" end)
        + (if (.alt | startswith("dnd")) then "  ·  Do Not Disturb" else "" end)
        + "\n<span size=\"small\" alpha=\"45%\">click  open   ·   right-click  do not disturb   ·   middle-click  clear all</span>"'
