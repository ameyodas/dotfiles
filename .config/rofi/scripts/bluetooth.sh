#!/bin/bash
# Bluetooth menu (click the Bluetooth icon in waybar), built like the Wi-Fi menu.
#
# Header: how many devices are connected. Rows: paired devices, connected ones first with their
# battery; pick one to connect or disconnect it. Bottom rows: Pair a new device… (KDE's Bluetooth
# settings, which has the pairing wizard) · Bluetooth off/on · Bluetooth settings.
# Right-click the icon opens the settings directly.
here="$(dirname "$(readlink -f "$0")")"
source "$here/menu-lib.sh"
NOTE_APP="Bluetooth"; NOTE_ICON="bluetooth"

I_BT=$'\U000F00AF' I_OFF=$'\U000F00B2' I_ADD=$'\U000F0415' I_SET=$'\U000F0493' I_CHECK=$'\U000F012C'
ACCENT="#7aa2f7" GREEN="#6ec882" RED="#ed5f6e"

bt() { timeout 10 bluetoothctl "$@" 2>/dev/null; }

icon_for() {   # the device's kind (bluetoothctl's Icon: field) -> a Material icon
    case "$1" in
        input-mouse)                    REPLY=$'\U000F037D' ;;
        input-keyboard)                 REPLY=$'\U000F030C' ;;
        input-gaming)                   REPLY=$'\U000F02B4' ;;
        audio-headset|audio-headphones) REPLY=$'\U000F02CB' ;;
        audio-card|audio-speakers)      REPLY=$'\U000F04C3' ;;
        phone)                          REPLY=$'\U000F03F2' ;;
        computer)                       REPLY=$'\U000F0322' ;;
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
        local mac name info kind connected battery n=0 on=() off=()
        while read -r _ mac name; do
            info=$(bt info "$mac")
            kind=$(awk '/Icon:/ { print $2; exit }' <<<"$info")
            connected=$(awk '/^\tConnected:/ { print $2; exit }' <<<"$info")
            battery=$(sed -n 's/.*Battery Percentage: .*(\([0-9]*\)).*/\1/p' <<<"$info" | head -n1)
            icon_for "$kind"
            if [ "$connected" = yes ]; then
                n=$((n + 1))
                on+=("$(row "$REPLY" "$name" "connected${battery:+ · $battery%}" "$GREEN" \
                        "  <span font_family=\"$ICON_FONT\" foreground=\"$GREEN\">$I_CHECK</span>")"$'\t'"on:$mac:$name")
            else
                off+=("$(row "$REPLY" "$name" 'paired')"$'\t'"off:$mac:$name")
            fi
        done < <(bt devices Paired)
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
    i=$(printf '%s\n' "${rows[@]}" | menu "$header" 420 "$lines" -no-custom)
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
