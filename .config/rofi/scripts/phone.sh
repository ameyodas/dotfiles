#!/bin/bash
# Phone menu (KDE Connect), opened from the notification center's phone button.
# Same rofi style as the power menu. Actions need the phone reachable (same network,
# KDE Connect app running); otherwise the menu just says so.
#   Ring phone · Send clipboard · Send a file… · Browse phone files

ICON_FONT="JetBrainsMono Nerd Font Mono"
row() { printf '<span font_family="%s" size="15pt" rise="-1pt">%s</span>   %s\n' "$ICON_FONT" "$1" "$2"; }
menu() { # menu <message> <rows...>
    local mesg="$1"; shift
    printf '%s\n' "$@" | rofi -dmenu -i -no-custom -markup-rows -format i -mesg "$mesg" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str '
            window   { width: 300px; }
            mainbox  { children: [ message, listview ]; spacing: 2px; padding: 10px; }
            message  { padding: 4px 14px 8px 14px; background-color: transparent; border: 0; }
            textbox  { font: "SF Pro Text 10"; text-color: rgba(255, 255, 255, 0.55); background-color: transparent; }
            listview { lines: 5; spacing: 2px; margin: 0; }
            element  { padding: 9px 14px; border-radius: 12px; }
            element-icon { enabled: false; }
            element-text { font: "SF Pro Text 11"; vertical-align: 0.5; }
        '
}
note() { notify-send -a "KDE Connect" -i smartphone "$1" "$2"; }

id=$(kdeconnect-cli -a --id-only 2>/dev/null | head -1)              # reachable phone
if [ -z "$id" ]; then
    name=$(kdeconnect-cli -l --name-only 2>/dev/null | head -1)
    choice=$(menu "${name:-Phone} · not connected" \
        "$(row 󰑓 'Try again')" "$(row 󰏗 'Open KDE Connect settings')")
    case "$choice" in
        0) kdeconnect-cli --refresh >/dev/null 2>&1; sleep 2; exec "$0" ;;
        1) setsid kdeconnect-app >/dev/null 2>&1 < /dev/null & ;;
    esac
    exit 0
fi

name=$(kdeconnect-cli -d "$id" --name 2>/dev/null || kdeconnect-cli -a --name-only | head -1)
bat=$(qdbus6 org.kde.kdeconnect "/modules/kdeconnect/devices/$id/battery" org.kde.kdeconnect.device.battery.charge 2>/dev/null)
header="$name${bat:+ · 󰁹 ${bat}%}"

choice=$(menu "$header" \
    "$(row 󰂞 'Ring phone')" \
    "$(row 󰅍 'Send clipboard')" \
    "$(row 󰈔 'Send a file…')" \
    "$(row 󰉋 'Browse phone files')")

case "$choice" in
0) kdeconnect-cli -d "$id" --ring && note "Ringing $name" "" ;;
1)  if wl-paste --list-types 2>/dev/null | grep -q '^image/'; then
        f="${XDG_RUNTIME_DIR:-/tmp}/clipboard-$(date +%s).png"; wl-paste --type image/png > "$f"
        kdeconnect-cli -d "$id" --share "$f" && note "Sent clipboard image to $name" ""
    else
        kdeconnect-cli -d "$id" --share-text "$(wl-paste --no-newline)" && note "Sent clipboard to $name" ""
    fi ;;
2)  f=$(zenity --file-selection --title="Send a file to $name" 2>/dev/null) && [ -n "$f" ] \
        && kdeconnect-cli -d "$id" --share "$f" && note "Sending to $name" "$(basename "$f")" ;;
3)  setsid dolphin "kdeconnect://$id/" >/dev/null 2>&1 < /dev/null & ;;
esac
