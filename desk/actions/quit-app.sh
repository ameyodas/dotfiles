#!/bin/bash
# Quit the focused app with a confirm step (Ctrl+Q). Ctrl+Q closes every window of an app at once
# (Zen, Windsurf, Claude, Dolphin), so this asks first when the app has more than one window open;
# with just one it quits straight away. The menu can also close only the focused window (as Super+Q
# does). Ctrl+Shift+Q never asks (binds.lua).
#   desk quit-app ADDRESS     ask if needed, then send the app its own Ctrl+Q
source "$(dirname "$(readlink -f "$0")")/../lib/menu-lib.sh"
d() { hyprctl dispatch "$1" >/dev/null; }

addr=$1; [ -n "$addr" ] || exit 0
# Count the windows of the same process, not the same app: Ctrl+Q quits one process, and some apps
# (Dolphin, opened again with Super+E) run each window as a process of its own.
read -r class pid < <(hyprctl clients -j | jq -r --arg a "$addr" '.[] | select(.address == $a) | "\(.class) \(.pid)"' | head -1)
[ -n "$class" ] || exit 0
n=$(hyprctl clients -j | jq --argjson p "$pid" '[.[] | select(.pid == $p)] | length')

name=${class##*.}; name=${name^}   # app.zen_browser.zen -> Zen, com.anthropic.Claude -> Claude
if [ "$n" -gt 1 ]; then
    # Enter still quits; the middle row closes just this window, like Super+Q
    i=$(printf '%s\n' "$(row $'\ueba8' "Quit $name" '' '#ed5f6e')" \
                      "$(row $'\ueb55' 'Close only this window')" \
                      "$(row $'\ueb77' 'Cancel')" |
        pick "$(esc_s "Quit $name? All $n of its windows close")" quick 3) || exit 0
    case $i in
        0) ;;
        1) d "hl.dsp.window.close({ window = \"address:$addr\" })"; exit 0 ;;
        *) exit 0 ;;
    esac
fi
d "hl.dsp.send_shortcut({ mods = \"CTRL\", key = \"Q\", window = \"address:$addr\" })"
"$(dirname "$(readlink -f "$0")")/relock.sh"   # if the app stays (asks first), its Num Lock is back
