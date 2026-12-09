#!/bin/bash
# Night light toggle for the swaync button: warmer screen colours via hyprsunset.
#   nightlight.sh           toggle (swaync passes SWAYNC_TOGGLE_STATE=true/false)
#   nightlight.sh status    prints true/false (swaync update-command, keeps the button lit correctly)
TEMP=4000   # Kelvin; lower = warmer

running() { pgrep -x hyprsunset >/dev/null; }

case "$1" in
    status) running && printf true || printf false; exit 0 ;;   # no newline: swaync only accepts exactly "true"
esac

want=${SWAYNC_TOGGLE_STATE:-$(running && echo false || echo true)}
if [ "$want" = true ]; then
    if ! command -v hyprsunset >/dev/null; then
        notify-send -a "Night light" -i dialog-warning "hyprsunset isn't installed" "Install it with: sudo pacman -S hyprsunset"
        exit 1
    fi
    running || setsid hyprsunset -t "$TEMP" >/dev/null 2>&1 < /dev/null &
else
    pkill -x hyprsunset
fi
