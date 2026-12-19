#!/bin/bash
# Window menu: click the window title in the middle of the bar (desk window-menu close: middle-click, closes it).
# Float/tile · pin on every workspace · fullscreen · center · move to a workspace · hide · close.
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
source "$(dirname "$(readlink -f "$0")")/../lib/menu-lib.sh"
d() { hyprctl dispatch "$1" >/dev/null; }

w=$(hyprctl activewindow -j)
addr=$(jq -r '.address // empty' <<<"$w"); [ -n "$addr" ] || exit 0
W="window = \"address:$addr\""
[ "$1" = close ] && { d "hl.dsp.window.close({ $W })"; exit 0; }   # middle-click on the title
IFS=$'\t' read -r class title floating pinned fs ws < <(jq -r '[.class, .title, .floating, .pinned, .fullscreen, .workspace.id] | @tsv' <<<"$w")

acts=(); ids=()
add() { acts+=("$(row "$1" "$2" "${3:-}" "${4:-}")"); ids+=("$5"); }
if [ "$floating" = true ]; then add  'Tile' 'back into the layout' '' tile
else                            add  'Float' 'free-moving window' '' float; fi
if [ "$pinned" = true ]; then add  'Unpin' 'only on this workspace again' '' pin
else                          add  'Pin' 'floats on every workspace' '' pin; fi
if [ "$fs" != 0 ] && [ "$fs" != false ]; then add  'Exit fullscreen' '' '' fullscreen
else                                           add  'Fullscreen' '' '' fullscreen; fi
[ "$floating" = true ] && add  'Center' '' '' center
add  'Move to workspace…' "now on $ws" '' move
add  'Hide' 'Super+Shift+H brings it back' '' hide
add  'Close' '' '#ed5f6e' close

i=$(printf '%s\n' "${acts[@]}" | pick "$(esc_s "${title:-$class}") · $(esc_s "$class")" quick ${#acts[@]})
[ -n "$i" ] || exit 0
case "${ids[$i]}" in
    tile|float) d "hl.dsp.window.float({ action = \"toggle\", $W })" ;;
    pin)        [ "$floating" = true ] || d "hl.dsp.window.float({ action = \"toggle\", $W })"
                d "hl.dsp.window.pin({ action = \"toggle\", $W })" ;;
    fullscreen) d "hl.dsp.window.fullscreen({ $W })" ;;
    center)     d "hl.dsp.window.center({ $W })" ;;
    hide)       ~/.local/bin/desk stash hide ;;
    close)      confirm "Close $(esc_s "${title:-$class}")? Unsaved work in it may be lost" $'\ueb55' 'Close' &&
                    d "hl.dsp.window.close({ $W })" ;;
    move)
        wsj=$(hyprctl workspaces -j)                  # once (it was asked again for every row)
        used=$(jq -r '[.[] | select(.id > 0) | .id] | join(" ")' <<<"$wsj")
        free=1; while [[ " $used " == *" $free "* ]]; do free=$((free + 1)); done
        opts=(); targets=()
        for n in 1 2 3 4 5 6 7 8 9 10; do
            [ "$n" = "$ws" ] && continue
            cnt=$(jq -r --argjson n "$n" '.[] | select(.id == $n) | .windows' <<<"$wsj")
            opts+=("$(row  "Workspace $n" "${cnt:+$cnt window$([ "${cnt:-0}" != 1 ] && echo s)}")"); targets+=("$n")
        done
        opts=("$(row  "Next empty workspace" "workspace $free")" "${opts[@]}"); targets=("$free" "${targets[@]}")
        j=$(printf '%s\n' "${opts[@]}" | pick "Move $(esc_s "$class") to…" quick 10)
        [ -n "$j" ] && d "hl.dsp.window.move({ workspace = \"${targets[$j]}\", $W })" ;;
esac
