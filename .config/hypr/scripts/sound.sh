#!/bin/bash
# System sounds: one short sound per desktop event, from an installed sound theme.
#   sound.sh <event>               play it (does nothing while sounds are off)
#   sound.sh on | off | toggle | status
#   sound.sh theme [ocean|oxygen|freedesktop|next]   show / set the theme (plays a sample)
#
# Events and who plays them:
#   notification, critical   swaync (scripts in swaync/config.json), not in do-not-disturb
#   volume                   volume keys (osd.py)
#   screenshot               screenshot-region.sh
#   record-start/-stop       screenrec.sh
#   plug, unplug             charger, sound-events.sh
#   device-in, device-out    USB devices, sound-events.sh
#   battery-low, battery-critical   battery-notify.sh
#   login                    Hyprland start (exec.lua)
# The theme also becomes GTK's sound theme, so apps that play their own event sounds match.
# Sounds the theme lacks come from freedesktop. State: ~/.local/state/sounds/

STATE="$HOME/.local/state/sounds"
THEMES=(ocean oxygen freedesktop)
VOLUME=0.6                       # pw-play volume, 0-1
# apps that play their own notification sound (or have a sound of their own here)
QUIET_APPS="^(Slack|slack|discord|Discord|Telegram.*|Signal|Battery|Hyprshot|Screen recorder|Caffeine|Palette|OSD)$"

theme() { cat "$STATE/theme" 2>/dev/null || echo ocean; }
is_on() { [ ! -e "$STATE/off" ]; }

# event -> sound names to try, in order (freedesktop sound naming spec)
names() {
    case "$1" in
        notification)     echo message-new-instant message ;;
        critical)         echo message-attention dialog-warning ;;
        volume)           echo audio-volume-change ;;
        screenshot)       echo camera-shutter screen-capture ;;
        record-start)     echo service-login dialog-information ;;
        record-stop)      echo completion-success complete ;;
        plug)             echo power-plug ;;
        unplug)           echo power-unplug ;;
        device-in)        echo device-added ;;
        device-out)       echo device-removed ;;
        battery-low)      echo battery-low dialog-warning ;;
        battery-critical) echo battery-caution dialog-warning ;;
        login)            echo desktop-login service-login ;;
        error)            echo dialog-error ;;
        *)                echo "$1" ;;          # any sound name from the theme works too
    esac
}

find_sound() {
    local t n ext
    for t in "$(theme)" freedesktop; do
        for n in $(names "$1"); do
            for ext in oga ogg wav; do
                [ -f "/usr/share/sounds/$t/stereo/$n.$ext" ] && { echo "/usr/share/sounds/$t/stereo/$n.$ext"; return; }
            done
        done
    done
}

play() {
    local f
    f=$(find_sound "$1")
    [ -n "$f" ] || return 1
    pw-play --volume "$VOLUME" "$f" >/dev/null 2>&1 &
}

set_theme() {
    mkdir -p "$STATE"
    echo "$1" > "$STATE/theme"
    # GTK apps' own event sounds use the same theme
    for ini in "$HOME/.config/gtk-3.0/settings.ini" "$HOME/.config/gtk-4.0/settings.ini"; do
        [ -f "$ini" ] && sed -i "s/^gtk-sound-theme-name=.*/gtk-sound-theme-name=$1/" "$ini"
    done
    gsettings set org.gnome.desktop.sound theme-name "$1" 2>/dev/null
}

case "$1" in
    on)     rm -f "$STATE/off"; play notification ;;
    off)    mkdir -p "$STATE"; touch "$STATE/off" ;;
    toggle) if is_on; then "$0" off; else "$0" on; fi ;;
    status) is_on && echo on || echo off ;;
    theme)
        case "$2" in
            "") theme ;;
            next)
                cur=$(theme); next=${THEMES[0]}
                for i in "${!THEMES[@]}"; do
                    [ "${THEMES[$i]}" = "$cur" ] && next=${THEMES[$(( (i + 1) % ${#THEMES[@]} ))]}
                done
                set_theme "$next"; play notification
                "$HOME/.config/hypr/scripts/osd.py" message "Sound theme · ${next^}" audio-volume-high >/dev/null 2>&1 ;;
            *)  [ -d "/usr/share/sounds/$2" ] || { echo "no sound theme '$2' in /usr/share/sounds" >&2; exit 1; }
                set_theme "$2"; play notification ;;
        esac ;;
    notification)
        # from swaync: skip low urgency, apps with their own sounds, and do-not-disturb.
        # Detached, so swaync never waits on us (the DND check calls back into swaync).
        is_on || exit 0
        [ "$SWAYNC_URGENCY" = "Low" ] && exit 0
        [[ "$SWAYNC_APP_NAME" =~ $QUIET_APPS ]] && exit 0
        (
            [ "$(swaync-client -D 2>/dev/null)" = "true" ] && [ "$SWAYNC_URGENCY" != "Critical" ] && exit 0
            if [ -n "$SWAYNC_SOUND_NAME" ] && [ -n "$(find_sound "$SWAYNC_SOUND_NAME")" ]; then
                play "$SWAYNC_SOUND_NAME"                          # the app asked for this sound
            elif [ "$SWAYNC_URGENCY" = "Critical" ]; then play critical
            else play notification; fi
        ) </dev/null >/dev/null 2>&1 &
        disown ;;
    volume)
        # key repeat sends many in a row: at most one tick every 90 ms
        is_on || exit 0
        now=$(date +%s%3N); last=$(cat "$STATE/last-volume" 2>/dev/null || echo 0)
        [ $(( now - last )) -lt 90 ] && exit 0
        mkdir -p "$STATE"; echo "$now" > "$STATE/last-volume"
        play volume ;;
    "")     sed -n '2,6p' "$0"; exit 1 ;;
    *)      is_on && play "$1" ;;
esac
exit 0
