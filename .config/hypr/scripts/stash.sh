#!/bin/bash
# Window stash ("minimize"): Super+H hides the focused window, Super+Shift+H (or the bar pill)
# lists hidden windows to bring one back onto the current workspace.
# Hidden windows live in the special workspace "stash"; they keep running.
#   stash.sh hide | menu | waybar
source ~/.config/rofi/scripts/menu-lib.sh
WS="special:stash"
signal() { pkill -RTMIN+10 -x waybar 2>/dev/null; }
d() { hyprctl dispatch "$1" >/dev/null; }

stashed() { hyprctl clients -j | jq -c --arg ws "$WS" '[.[] | select(.workspace.name == $ws)]'; }

icon_for() {   # class -> Tabler icon (same set as the workspace buttons)
    case "${1,,}" in
        kitty*|*wezterm*|*ghostty*) echo  ;;  *zen*|firefox|chromium*) echo  ;;
        *dolphin*) echo  ;;  *windsurf*|code*|*antigravity*) echo  ;;  *claude*) echo  ;;
        *slack*) echo  ;;  *limusic*|spotify) echo  ;;  *okular*) echo ﬐ ;;  mpv|vlc) echo  ;;
        *) echo  ;;
    esac
}

case "${1:-menu}" in
hide)
    w=$(hyprctl activewindow -j)
    addr=$(jq -r '.address // empty' <<<"$w"); [ -n "$addr" ] || exit 0
    [ "$(jq -r .pinned <<<"$w")" = true ] && d "hl.dsp.window.pin({ action = \"toggle\", window = \"address:$addr\" })"
    d "hl.dsp.window.move({ workspace = \"$WS\", follow = false, window = \"address:$addr\" })"
    signal ;;

menu)
    list=$(stashed); n=$(jq length <<<"$list")
    if [ "$n" -eq 0 ]; then notify-send -a Windows -i window -t 2500 "No hidden windows" "Super+H hides the focused window"; exit 0; fi
    rows=(); addrs=()
    while IFS=$'\t' read -r addr class title; do
        rows+=("$(row "$(icon_for "$class")" "${title:-$class}" "$class")"); addrs+=("$addr")
    done < <(jq -r '.[] | [.address, .class, .title] | @tsv' <<<"$list")
    [ "$n" -gt 1 ] && rows+=("$(row  'Bring all back')")
    i=$(printf '%s\n' "${rows[@]}" | menu "Hidden windows · $n · pick one to bring it back" 480 $((n + (n > 1))))
    [ -n "$i" ] || exit 0
    cur=$(hyprctl activeworkspace -j | jq -r .id)
    if [ "$i" -ge "$n" ]; then pick=("${addrs[@]}"); else pick=("${addrs[$i]}"); fi
    for a in "${pick[@]}"; do d "hl.dsp.window.move({ workspace = \"$cur\", follow = false, window = \"address:$a\" })"; done
    d "hl.dsp.focus({ window = \"address:${pick[-1]}\" })"
    signal ;;

waybar)
    list=$(stashed); n=$(jq length <<<"$list")
    if [ "$n" -eq 0 ]; then echo '{"text":"","class":"empty"}'; exit 0; fi
    tip=$(jq -r '[.[] | .title // .class] | join("\\n")' <<<"$list" | sed 's/"/\\"/g')
    printf '{"text":"<span size=\\"120%%\\" rise=\\"-1298\\"></span> %d","class":"stashed","tooltip":"Hidden windows (click to bring back):\\n%s"}\n' "$n" "$tip" ;;
esac
