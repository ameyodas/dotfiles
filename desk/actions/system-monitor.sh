#!/bin/bash
# System monitor drop-down (Super+Shift+Esc, or click the busy pill on the bar):
# shows/hides btop, kept running in the hidden "monitor" workspace.
if hyprctl clients -j | jq -e 'any(.[]; .class == "kitty-btop")' >/dev/null; then
    hyprctl dispatch 'hl.dsp.workspace.toggle_special("monitor")' >/dev/null
else
    hyprctl dispatch 'hl.dsp.exec_cmd("kitty --class kitty-btop --title \"System monitor\" btop", { workspace = "special:monitor", float = true, size = "monitor_w*0.7 monitor_h*0.7", center = true })' >/dev/null
fi
