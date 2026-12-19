#!/bin/bash
# Wi-Fi menu (click the network pill in waybar). Replaces nm-applet's tray icon and its menu.
#
# Header: the current network, its signal and your IP. Rows: nearby networks, the connected one
# first, then strongest first. Pick one to connect: saved networks connect straight away, new
# secured ones ask for the password right here. Pick the connected one for Disconnect · Forget ·
# Copy IP · Details. Bottom rows: Wi-Fi off/on · Rescan · Hidden network… · VPNs (if you have any)
# · Network settings (nm-connection-editor). Right-click the pill opens the settings directly.
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
here="$(dirname "$(readlink -f "$0")")"
source "$here/../lib/menu-lib.sh"
NOTE_APP="Wi-Fi"; NOTE_ICON="network-wireless"

I_OFF=$'\U0000ecfa' I_ON=$'\U0000eb52' I_SCAN=$'\U0000eb13' I_HIDDEN=$'\U0000eb0b' I_VPN=$'\U0000ed58'
I_SET=$'\U0000eb20' I_DISC=$'\U0000ecfa' I_FORGET=$'\U0000eb41' I_COPY=$'\U0000ea7a' I_INFO=$'\U0000eac5'
I_CHECK=$'\U0000ea5e'
ACCENT="#7aa2f7" GREEN="#6ec882" RED="#ed5f6e"

IFACE=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2 == "wifi" { print $1; exit }')

unesc() { local s=${1//\\:/:}; printf '%s' "${s//\\\\/\\}"; }      # nmcli -t escapes ':' and '\'
# signal icon: the bar's Wi-Fi icon in the same three strengths as the waybar pill (WifiLevels font)
bars() {
    local w="font_family='WifiLevels' size='13.2pt' rise='-1464'"
    if   (( $1 >= 67 )); then REPLY="<span $w>"$'\uE000'"</span>"
    elif (( $1 >= 34 )); then REPLY="<span $w alpha='35%'>"$'\uE000'"</span><span $w>"$'\uE002'"</span>"
    else                      REPLY="<span $w alpha='35%'>"$'\uE000'"</span><span $w>"$'\uE001'"</span>"
    fi
}

# saved Wi-Fi profiles: ssid -> profile name; VPN profiles: name -> type
declare -A SAVED VPNS
load_profiles() {
    local line type name ssid wifi=()
    while IFS= read -r line; do
        type=${line##*:}; name=$(unesc "${line%:*}")
        case "$type" in
            802-11-wireless) wifi+=("$name") ;;
            vpn|wireguard)   VPNS["$name"]=$type ;;
        esac
    done < <(nmcli -t -f NAME,TYPE connection show)
    # each saved network's SSID: all at once, not one nmcli after another (the menu waited on them)
    while IFS=$'\t' read -r name ssid; do
        SAVED["$(unesc "$ssid")"]=$name
    done < <(for name in "${wifi[@]}"; do
                 printf '%s\t%s\n' "$name" "$(nmcli -g 802-11-wireless.ssid connection show "$name" 2>/dev/null)" &
             done; wait)
}

# connect / disconnect run after the menu has closed; the result comes as a notification
attempt() {   # attempt <doing> <done> <command...>
    local doing=$1 done=$2 out; shift 2
    note "$doing…"
    if out=$(timeout 45 "$@" 2>&1); then note "$done"; return 0; fi
    note "Couldn't finish: ${doing,}" "$(printf '%s' "$out" | sed 's/^Error: //' | tail -n 2)"
    return 1
}

connect() {   # connect <ssid> <security>
    local ssid=$1 sec=$2 pw
    if [ -n "${SAVED[$ssid]}" ]; then
        attempt "Connecting to $ssid" "Connected to $ssid" nmcli connection up id "${SAVED[$ssid]}" && return
        # a saved network whose password changed: ask once, store it, try again
        [ -n "$sec" ] && [ "$sec" != "--" ] || return
        pw=$(ask "The saved password for $ssid didn't work. Enter it again" "Password" -password) || return
        [ -n "$pw" ] || return
        nmcli connection modify id "${SAVED[$ssid]}" wifi-sec.psk "$pw" &&
            attempt "Connecting to $ssid" "Connected to $ssid" nmcli connection up id "${SAVED[$ssid]}"
    elif [ -z "$sec" ] || [ "$sec" = "--" ]; then
        attempt "Connecting to $ssid" "Connected to $ssid" nmcli device wifi connect "$ssid" ifname "$IFACE"
    else
        pw=$(ask "Password for $ssid  ·  $sec" "Password" -password) || return
        [ -n "$pw" ] || return
        attempt "Connecting to $ssid" "Connected to $ssid" nmcli device wifi connect "$ssid" password "$pw" ifname "$IFACE"
    fi
}

current_menu() {   # current_menu <ssid> <signal> <security>
    local ssid=$1 ip gw dns
    ip=$(nmcli -g IP4.ADDRESS device show "$IFACE" | head -n1); ip=${ip%/*}
    gw=$(nmcli -g IP4.GATEWAY device show "$IFACE")
    dns=$(nmcli -g IP4.DNS device show "$IFACE" | paste -sd ' ' | sed 's/ | /, /g')
    local acts=("$(row "$I_DISC" 'Disconnect')" "$(row "$I_COPY" 'Copy IP address' "$ip")"
                "$(row "$I_INFO" 'Connection details')" "$(row "$I_FORGET" 'Forget this network' '' "$RED")")
    case $(printf '%s\n' "${acts[@]}" | pick "$ssid · connected" quick 4) in
        0) attempt "Disconnecting from $ssid" "Disconnected from $ssid" nmcli device disconnect "$IFACE" ;;
        1) printf '%s' "$ip" | wl-copy && note "Copied IP address" "$ip" ;;
        2) note "$ssid" "Signal $2% · ${3:-open}
IP $ip · gateway ${gw:-–}
DNS ${dns:-–} · $IFACE" ;;
        3) confirm "Forget $ssid? Its saved password is deleted" "$I_FORGET" "Forget $ssid" &&
               attempt "Forgetting $ssid" "Forgot $ssid" nmcli connection delete id "${SAVED[$ssid]:-$ssid}" ;;
    esac
}

hidden() {
    local ssid pw
    ssid=$(ask "Connect to a hidden network" "Network name (SSID)") || return
    [ -n "$ssid" ] || return
    pw=$(ask "Password for $ssid (leave empty if it's open)" "Password" -password) || return
    if [ -n "$pw" ]; then
        attempt "Connecting to $ssid" "Connected to $ssid" nmcli device wifi connect "$ssid" password "$pw" hidden yes ifname "$IFACE"
    else
        attempt "Connecting to $ssid" "Connected to $ssid" nmcli device wifi connect "$ssid" hidden yes ifname "$IFACE"
    fi
}

main() {
    [ -n "$IFACE" ] || { note "No Wi-Fi adapter found"; exec nm-connection-editor; }
    load_profiles
    local rows=() kinds=() radio active="" header
    radio=$(nmcli radio wifi)

    if [ "$radio" = enabled ]; then
        # nearby networks: one row per name, its strongest signal; the connected one first
        declare -A sig sec
        local line inuse s rest ssid
        while IFS= read -r line; do
            inuse=${line:0:1}; rest=${line:2}
            s=${rest%%:*}; rest=${rest#*:}
            ssid=$(unesc "${rest#*:}"); [ -n "$ssid" ] || continue      # hidden networks show no name
            [ "$inuse" = "*" ] && active=$ssid
            if [ -z "${sig[$ssid]}" ] || [ "$s" -gt "${sig[$ssid]}" ]; then sig[$ssid]=$s; sec[$ssid]=${rest%%:*}; fi
        done < <(nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID device wifi list --rescan no 2>/dev/null)

        if [ -n "$active" ]; then
            local ip; ip=$(nmcli -g IP4.ADDRESS device show "$IFACE" | head -n1)
            header="Wi-Fi · $active · ${sig[$active]}%${ip:+ · ${ip%/*}}"
        else
            header="Wi-Fi · not connected"
        fi
        while IFS=$'\t' read -r s ssid; do
            bars "${sig[$ssid]}"
            local detail="${sig[$ssid]}%" color="" mark=""
            if [ "$ssid" = "$active" ]; then
                detail="connected · $detail"; color=$GREEN
                mark="  <span font_family=\"$ICON_FONT\" size=\"13.2pt\" rise=\"-1464\" foreground=\"$GREEN\">$I_CHECK</span>"
            elif [ -n "${SAVED[$ssid]}" ]; then detail="saved · $detail"
            elif [ -z "${sec[$ssid]}" ] || [ "${sec[$ssid]}" = "--" ]; then detail="open · $detail"
            else detail="${sec[$ssid]} · $detail"; fi
            rows+=("$(row "$REPLY" "$ssid" "$detail" "$color" "$mark")"); kinds+=("net:$ssid")
        done < <(for ssid in "${!sig[@]}"; do
                     printf '%s\t%s\n' "$([ "$ssid" = "$active" ] && echo 999 || echo "${sig[$ssid]}")" "$ssid"
                 done | sort -t$'\t' -k1,1nr)
        [ ${#sig[@]} -gt 0 ] || { rows+=("$(row "$I_SCAN" 'No networks found yet' 'Rescan below')"); kinds+=("act:scan"); }

        rows+=("$(row "$I_SCAN" 'Rescan')");                     kinds+=("act:scan")
        rows+=("$(row "$I_HIDDEN" 'Connect to a hidden network…')"); kinds+=("act:hidden")
        rows+=("$(row "$I_OFF" 'Turn Wi-Fi off' '' "$RED")");   kinds+=("act:off")
    else
        header="Wi-Fi is off"
        rows+=("$(row "$I_ON" 'Turn Wi-Fi on' '' "$ACCENT")");  kinds+=("act:on")
    fi

    local name state
    for name in "${!VPNS[@]}"; do
        state=$(nmcli -g GENERAL.STATE connection show id "$name" 2>/dev/null)
        rows+=("$(row "$I_VPN" "$name" "${VPNS[$name]} · ${state:-off}" "$([ -n "$state" ] && echo "$GREEN")")")
        kinds+=("vpn:$name")
    done
    rows+=("$(row "$I_SET" 'Network settings')"); kinds+=("act:settings")

    local i lines=$(( ${#rows[@]} < 12 ? ${#rows[@]} : 12 ))
    i=$(printf '%s\n' "${rows[@]}" | pick "$header" quick "$lines" -no-custom)
    [ -n "$i" ] && [ "$i" -ge 0 ] 2>/dev/null || exit 0
    local kind=${kinds[$i]}

    case "$kind" in
        net:*)  ssid=${kind#net:}
                if [ "$ssid" = "$active" ]; then current_menu "$ssid" "${sig[$ssid]}" "${sec[$ssid]}"
                else connect "$ssid" "${sec[$ssid]}"; fi ;;
        vpn:*)  name=${kind#vpn:}
                if [ -n "$(nmcli -g GENERAL.STATE connection show id "$name" 2>/dev/null)" ]; then
                    attempt "Disconnecting $name" "$name disconnected" nmcli connection down id "$name"
                else
                    attempt "Connecting to $name" "Connected to $name" nmcli connection up id "$name"
                fi ;;
        act:scan)     nmcli device wifi rescan ifname "$IFACE" 2>/dev/null; sleep 3; exec "$0" ;;
        act:hidden)   hidden ;;
        act:off)      nmcli radio wifi off && note "Wi-Fi off" ;;
        act:on)       nmcli radio wifi on && note "Wi-Fi on" "Looking for networks…"; sleep 4; exec "$0" ;;
        act:settings) setsid nm-connection-editor >/dev/null 2>&1 < /dev/null & ;;
    esac
}

main
