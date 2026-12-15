#!/bin/bash
# Night light toggle (Spotlight action, swaync button): warmer screen colours via hyprsunset.
#   nightlight.sh           toggle (swaync passes SWAYNC_TOGGLE_STATE=true/false)
#   nightlight.sh status    prints true/false (swaync update-command, keeps the button lit correctly)
# hyprsunset runs as its own transient user unit (nightlight.service), so it doesn't die with
# whatever started it (Spotlight's or swaync's service restarting used to switch it off).
TEMP=4000   # Kelvin; lower = warmer

running() { systemctl --user -q is-active nightlight.service || pgrep -x hyprsunset >/dev/null; }

case "$1" in
    status) running && printf true || printf false; exit 0 ;;   # no newline: swaync only accepts exactly "true"
esac

want=${SWAYNC_TOGGLE_STATE:-$(running && echo false || echo true)}
if [ "$want" = true ]; then
    if ! command -v hyprsunset >/dev/null; then
        notify-send -a "Night light" -i dialog-warning "hyprsunset isn't installed" "Install it with: sudo pacman -S hyprsunset"
        exit 1
    fi
    running || systemd-run --user --quiet --collect --unit=nightlight hyprsunset -t "$TEMP"
else
    systemctl --user stop nightlight.service 2>/dev/null
    pkill -x hyprsunset   # one started some other way
fi
