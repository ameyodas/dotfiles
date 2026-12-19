#!/bin/bash
# Bluetooth menu (click the Bluetooth icon in waybar), built like the Wi-Fi menu.
#
# Header: how many devices are connected. Rows: paired devices, connected ones first with their
# battery; pick one to connect or disconnect it. Bottom rows: Pair a new device… (KDE's Bluetooth
# settings, which has the pairing wizard) · Bluetooth off/on · Bluetooth settings.
# Right-click the icon opens the settings directly.
#   desk bluetooth            the menu
# desk bluetooth toggle | status: the notification centre's Bluetooth button (swaync passes
# SWAYNC_TOGGLE_STATE=true/false; status prints true/false from the adapter itself)
powered() { bluetoothctl show 2>/dev/null | grep -q "Powered: yes"; }
case "$1" in
    status) powered && printf true || printf false; exit 0 ;;
    toggle)
        want=${SWAYNC_TOGGLE_STATE:-$(powered && echo false || echo true)}
        if [ "$want" = true ]; then bluetoothctl power on >/dev/null; state=on icon=bluetooth-active
        else bluetoothctl power off >/dev/null; state=off icon=bluetooth-disabled; fi
        notify-send -a Bluetooth -i "$icon" -t 2500 -h string:x-canonical-private-synchronous:bluetooth "Bluetooth $state"
        exit 0 ;;
esac
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
here="$(dirname "$(readlink -f "$0")")"
source "$here/../lib/menu-lib.sh"
NOTE_APP="Bluetooth"; NOTE_ICON="bluetooth"

I_BT=$'\U0000ea37' I_OFF=$'\U0000eceb' I_ADD=$'\U0000eb0b' I_SET=$'\U0000eb20' I_CHECK=$'\U0000ea5e'
ACCENT="#7aa2f7" GREEN="#6ec882" RED="#ed5f6e"

bt() { timeout 10 bluetoothctl "$@" 2>/dev/null; }

icon_for() {   # the device's kind (bluetoothctl's Icon: field) -> a Tabler icon
    case "$1" in
        input-mouse)                    REPLY=$'\U0000eaf9' ;;
        input-keyboard)                 REPLY=$'\U0000ebd6' ;;
        input-gaming)                   REPLY=$'\U0000f1d2' ;;
        audio-headset|audio-headphones) REPLY=$'\U0000eabd' ;;
        audio-card|audio-speakers)      REPLY=$'\U0000ea8b' ;;
        phone)                          REPLY=$'\U0000eb09' ;;
        computer)                       REPLY=$'\U0000eb64' ;;
        *)                              REPLY=$I_BT ;;
    esac
}

attempt() {   # attempt <doing> <done> <command...>   (runs after the menu has closed)
    local doing=$1 done=$2 out; shift 2
    note "$doing…"
    if out=$(timeout 30 "$@" 2>&1) && ! grep -qi "failed\|not available" <<<"$out"; then note "$done"; return 0; fi
    note "Couldn't finish: ${doing,}" "$(printf '%s' "$out" | grep -v '^\[' | tail -n 2)"
    return 1
}

settings() { setsid systemsettings kcm_bluetooth >/dev/null 2>&1 < /dev/null & }

main() {
    command -v bluetoothctl >/dev/null || { settings; exit 0; }
    local rows=() kinds=() header powered
    powered=$(bt show | awk '/Powered:/ { print $2; exit }')

    if [ -z "$powered" ]; then
        note "No Bluetooth adapter found"; settings; exit 0
    elif [ "$powered" = yes ]; then
        local mac name info kind connected battery n=0 on=() off=() devs=() tmp d
        # every paired device's details at once (one bluetoothctl after another made the menu wait)
        while read -r _ mac name; do devs+=("$mac $name"); done < <(bt devices Paired)
        tmp=$(mktemp -d)
        for d in "${devs[@]}"; do bt info "${d%% *}" > "$tmp/${d%% *}" & done; wait
        for d in "${devs[@]}"; do
            mac=${d%% *}; name=${d#* }
            info=$(<"$tmp/$mac")
            kind=$(awk '/Icon:/ { print $2; exit }' <<<"$info")
            connected=$(awk '/^\tConnected:/ { print $2; exit }' <<<"$info")
            battery=$(sed -n 's/.*Battery Percentage: .*(\([0-9]*\)).*/\1/p' <<<"$info" | head -n1)
            icon_for "$kind"
            if [ "$connected" = yes ]; then
                n=$((n + 1))
                on+=("$(row "$REPLY" "$name" "connected${battery:+ · $battery%}" "$GREEN" \
                        "  <span font_family=\"$ICON_FONT\" size=\"13.2pt\" rise=\"-1464\" foreground=\"$GREEN\">$I_CHECK</span>")"$'\t'"on:$mac:$name")
            else
                off+=("$(row "$REPLY" "$name" 'paired')"$'\t'"off:$mac:$name")
            fi
        done
        rm -rf "$tmp"
        local r
        for r in "${on[@]}" "${off[@]}"; do rows+=("${r%$'\t'*}"); kinds+=("${r##*$'\t'}"); done
        header="Bluetooth · $([ "$n" -gt 0 ] && echo "$n connected" || echo "nothing connected")"
        rows+=("$(row "$I_ADD" 'Pair a new device…')");          kinds+=("act:pair")
        rows+=("$(row "$I_OFF" 'Turn Bluetooth off' '' "$RED")"); kinds+=("act:off")
    else
        header="Bluetooth is off"
        rows+=("$(row "$I_BT" 'Turn Bluetooth on' '' "$ACCENT")"); kinds+=("act:on")
    fi
    rows+=("$(row "$I_SET" 'Bluetooth settings')"); kinds+=("act:settings")

    local i lines=$(( ${#rows[@]} < 10 ? ${#rows[@]} : 10 ))
    i=$(printf '%s\n' "${rows[@]}" | pick "$header" quick "$lines" -no-custom)
    [ -n "$i" ] && [ "$i" -ge 0 ] 2>/dev/null || exit 0
    local k=${kinds[$i]} rest
    rest=${k#*:}; mac=${rest:0:17}; name=${rest:18}   # on:/off:<MAC>:<name>; a MAC is 17 characters

    case "$k" in
        on:*)  attempt "Disconnecting $name" "$name disconnected" bluetoothctl disconnect "$mac" ;;
        off:*) attempt "Connecting to $name" "Connected to $name" bluetoothctl connect "$mac" ;;
        act:off) bt power off >/dev/null && note "Bluetooth off" ;;
        act:on)  bt power on >/dev/null && note "Bluetooth on" || note "Couldn't turn Bluetooth on" "Is it blocked? Try: rfkill unblock bluetooth" ;;
        act:pair|act:settings) settings ;;
    esac
}

main
