#!/bin/bash
# Window stash ("minimize"): Super+H hides the focused window, Super+Shift+H (or the bar pill)
# lists hidden windows to bring one back onto the current workspace.
# Hidden windows live in the special workspace "stash"; they keep running.
#   desk stash hide | menu | waybar
source "$(dirname "$(readlink -f "$0")")/../lib/menu-lib.sh"
WS="special:stash"
signal() { pkill -RTMIN+10 -x waybar 2>/dev/null; }
d() { hyprctl dispatch "$1" >/dev/null; }

stashed() { hyprctl clients -j | jq -c --arg ws "$WS" '[.[] | select(.workspace.name == $ws)]'; }

icon_for() {   # class -> Tabler icon (same set as the workspace buttons)
    case "${1,,}" in
        kitty|kitty-scratch|kitty-btop) echo  ;;   # kitty
        org.wezfurlong.wezterm) echo  ;;   # WezTerm
        com.mitchellh.ghostty) echo  ;;   # Ghostty
        *zen*) echo  ;;   # Zen
        firefox|org.mozilla.firefox) echo  ;;   # Firefox
        chromium|google-chrome*) echo  ;;   # Chrome
        org.kde.dolphin|dolphin) echo  ;;   # Dolphin
        thunar) echo  ;;   # Thunar
        code|code-oss|code-url-handler) echo  ;;   # VS Code
        windsurf) echo  ;;   # Windsurf
        antigravity*) echo  ;;   # Antigravity
        com.anthropic.claude|claude*) echo  ;;   # Claude
        slack) echo  ;;   # Slack
        discord|vesktop|com.discordapp.discord) echo  ;;   # Discord
        spotify) echo  ;;   # Spotify
        *limusic*) echo  ;;   # Music
        org.kde.elisa|elisa) echo  ;;   # Elisa
        org.kde.okular|okular) echo ﬐ ;;   # Okular
        org.kde.gwenview|gwenview) echo  ;;   # Gwenview
        imv|swappy) echo  ;;   # Image
        mpv) echo  ;;   # mpv
        vlc) echo 喝 ;;   # VLC
        obsidian) echo  ;;   # Obsidian
        postman) echo  ;;   # Postman
        pgadmin*) echo  ;;   # pgAdmin
        org.pulseaudio.pavucontrol|pavucontrol) echo  ;;   # Volume
        dev.ameyo.clipboardmanager) echo  ;;   # Clipboard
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
    pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
    list=$(stashed); n=$(jq length <<<"$list")
    if [ "$n" -eq 0 ]; then notify-send -a Windows -i window -t 2500 "No hidden windows" "Super+H hides the focused window"; exit 0; fi
    rows=(); addrs=()
    while IFS=$'\t' read -r addr class title; do
        rows+=("$(row "$(icon_for "$class")" "${title:-$class}" "$class")"); addrs+=("$addr")
    done < <(jq -r '.[] | [.address, .class, .title] | @tsv' <<<"$list")
    [ "$n" -gt 1 ] && rows+=("$(row  'Bring all back')")
    i=$(printf '%s\n' "${rows[@]}" | pick "Hidden windows · $n · pick one to bring it back" quick $((n + (n > 1))))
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
    printf '{"text":"<span font_family=\\"tabler-icons\\" size=\\"120%%\\" rise=\\"-1298\\"></span> %d","class":"stashed","tooltip":"Hidden windows (click to bring back):\\n%s"}\n' "$n" "$tip" ;;
esac
