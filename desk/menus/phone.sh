#!/bin/bash
# Phone menu (KDE Connect), opened from the notification center's phone button.
# The shared short menu (menu-lib.sh), like the power menu. Actions need the phone reachable (same network,
# KDE Connect app running); otherwise the menu just says so.
#   Ring phone · Send clipboard · Send a file… · Browse phone files

pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
source "$(dirname "$(readlink -f "$0")")/../lib/menu-lib.sh"   # row, pick: the shared menu look
note() { notify-send -a Phone -i smartphone "$1" "$2"; }

id=$(kdeconnect-cli -a --id-only 2>/dev/null | head -1)              # reachable phone
if [ -z "$id" ]; then
    name=$(kdeconnect-cli -l --name-only 2>/dev/null | head -1)
    choice=$(printf '%s\n' "$(row  'Try again')" \
    "$(row  'Open KDE Connect settings')" | pick "${name:-Phone} · not connected" quick 2)
    case "$choice" in
        0) kdeconnect-cli --refresh >/dev/null 2>&1; sleep 2; exec "$0" ;;
        1) setsid kdeconnect-app >/dev/null 2>&1 < /dev/null & ;;
    esac
    exit 0
fi

name=$(kdeconnect-cli -d "$id" --name 2>/dev/null || kdeconnect-cli -a --name-only | head -1)
bat=$(qdbus6 org.kde.kdeconnect "/modules/kdeconnect/devices/$id/battery" org.kde.kdeconnect.device.battery.charge 2>/dev/null)
header="$name${bat:+ ·  ${bat}%}"

choice=$(printf '%s\n' "$(row  'Ring phone')" \
    "$(row  'Send clipboard')" \
    "$(row  'Send a file…')" \
    "$(row  'Browse phone files')" | pick "$header" quick 4)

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
