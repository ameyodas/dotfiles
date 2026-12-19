#!/bin/bash
# Sound menu (right-click the volume in waybar), in the same style as the Wi-Fi and Bluetooth menus.
#
# Header: the current output and its volume. Rows: outputs (speakers, headphones, HDMI, Bluetooth),
# then microphones; the one in use has a check. Pick one to make it the default: playing sounds
# move over to it. Bottom row: Sound settings (KDE's audio page).
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
here="$(dirname "$(readlink -f "$0")")"
source "$here/../lib/menu-lib.sh"
NOTE_APP="Sound"; NOTE_ICON="audio-volume-high"

I_SPK=$'\U0000ea8b' I_HP=$'\U0000eabd' I_HDMI=$'\U0000ea89' I_MIC=$'\U0000eaf0' I_SET=$'\U0000eb20'
I_CHECK=$'\U0000ea5e' GREEN="#6ec882"

out_icon() {   # <sink name> <port name>
    case "$1 $2" in
        *bluez*)                 REPLY=$I_HP ;;
        *[Hh]eadphone*|*[Hh]eadset*) REPLY=$I_HP ;;
        *hdmi*|*HDMI*|*DisplayPort*) REPLY=$I_HDMI ;;
        *)                       REPLY=$I_SPK ;;
    esac
}

main() {
    command -v pactl >/dev/null || exit 0
    local def_sink def_src rows=() kinds=() header
    def_sink=$(pactl get-default-sink); def_src=$(pactl get-default-source)
    local check="  <span font_family=\"$ICON_FONT\" size=\"13.2pt\" rise=\"-1464\" foreground=\"$GREEN\">$I_CHECK</span>"

    # one row per output; an output with several usable ports (e.g. speaker and headphone jack on
    # one card) gets a row per port
    local name desc port pdesc vol active S=$'\x1f'   # unit separator: empty fields survive read
    while IFS=$S read -r name desc port pdesc vol active; do
        out_icon "$name" "$port"
        local label=$desc; [ -n "$port" ] && label="$desc · $pdesc"
        if [ "$name" = "$def_sink" ] && { [ -z "$port" ] || [ "$port" = "$active" ]; }; then
            rows+=("$(row "$REPLY" "$label" "in use · $vol" "$GREEN" "$check")")
            header="Sound · $label · $vol"
        else
            rows+=("$(row "$REPLY" "$label" 'output')")
        fi
        kinds+=("sink$S$name$S$port")
    done < <(pactl -f json list sinks | jq -r '.[] |
        (.volume | to_entries[0].value.value_percent) as $v |
        [.ports[] | select(.availability != "not available")] as $p |
        if ($p | length) > 1 then $p[] | [$v, .name, .description] else [$v, "", ""] end as [$vol, $port, $pdesc] |
        [.name, .description, $port, $pdesc, $vol, (.active_port // "")] | join("\u001f")')

    while IFS=$S read -r name desc; do
        if [ "$name" = "$def_src" ]; then rows+=("$(row "$I_MIC" "$desc" 'microphone · in use' "$GREEN" "$check")")
        else                              rows+=("$(row "$I_MIC" "$desc" 'microphone')"); fi
        kinds+=("source$S$name$S")
    done < <(pactl -f json list sources | jq -r '.[] | select(.monitor_source == "" and (.name | endswith(".monitor") | not)) | [.name, .description] | join("\u001f")')

    rows+=("$(row "$I_SET" 'Sound settings')"); kinds+=("settings$S$S")

    local i lines=$(( ${#rows[@]} < 10 ? ${#rows[@]} : 10 ))
    i=$(printf '%s\n' "${rows[@]}" | pick "${header:-Sound}" quick "$lines" -no-custom)
    [ -n "$i" ] && [ "$i" -ge 0 ] 2>/dev/null || exit 0
    local kind
    IFS=$S read -r kind name port <<<"${kinds[$i]}"
    case "$kind" in
        sink)     pactl set-default-sink "$name" && { [ -z "$port" ] || pactl set-sink-port "$name" "$port"; } ;;
        source)   pactl set-default-source "$name" ;;
        settings) setsid systemsettings kcm_pulseaudio >/dev/null 2>&1 < /dev/null & ;;
    esac
}

main
