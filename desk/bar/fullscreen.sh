#!/bin/bash
# Fullscreen pill for waybar: shown only while a window is maximized (Super+F) or fullscreen
# (Super+Shift+F) on any workspace; hidden otherwise. Sits in the windows island next to the
# hidden-windows pill. Tooltip: which windows, and where. Click: puts them all back to normal.
#   desk fullscreen           -> waybar JSON, one line per change (Hyprland events, no polling)
#   desk fullscreen restore   -> un-maximize / leave fullscreen for every such window
d() { hyprctl dispatch "$1" >/dev/null; }
# windows on normal workspaces (not hidden ones) that are maximized (1) or fullscreen (2)
full() { hyprctl clients -j | jq -c '[.[] | select(.workspace.id > 0 and .fullscreen > 0)]'; }

if [ "$1" = restore ]; then
    full | jq -r '.[] | "\(.address) \(.fullscreen)"' | while read -r a fs; do
        mode=maximized; [ "$fs" = 2 ] && mode=fullscreen
        d "hl.dsp.window.fullscreen({ mode = \"$mode\", action = \"unset\", window = \"address:$a\" })"
    done
    exit 0
fi

emit() {
    local list n tip
    list=$(full); n=$(jq length <<<"$list")
    if [ "$n" -eq 0 ]; then echo '{"text":"","class":"empty"}'; return; fi
    tip=$(jq -r '[.[] | "\(.title // .class) · \(if .fullscreen == 2 then "fullscreen" else "maximized" end) on \(.workspace.name)"] | join("\\n")' <<<"$list" | sed 's/"/\\"/g')
    local count=""; [ "$n" -gt 1 ] && count=" $n"
    printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\">\\ueaea</span>%s","class":"full","tooltip":"%s\\n(click to restore)"}\n' "$count" "$tip"
}

last=$(emit); echo "$last"
sock="$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock"
socat -U - "UNIX-CONNECT:$sock" | while read -r ev; do
    case ${ev%%>>*} in
        fullscreen|closewindow|openwindow|movewindowv2)
            out=$(emit); [ "$out" != "$last" ] && { echo "$out"; last=$out; } ;;
    esac
done
