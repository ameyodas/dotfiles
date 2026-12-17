#!/bin/bash
# Night light (Spotlight action, swaync button, schedule): warmer screen colours via hyprsunset.
#   desk night-light           toggle (swaync passes SWAYNC_TOGGLE_STATE=true/false)
#   desk night-light on|off    switch it
#   desk night-light status    prints true/false (swaync update-command, keeps the button lit correctly)
#   desk night-light auto      the schedule (nightlight-schedule.timer, every few minutes): switches it
#                           only when FROM or UNTIL has passed since its last run, so a manual
#                           toggle holds until the next change-over. At login it always applies.
# hyprsunset runs as its own transient user unit (nightlight.service), so it doesn't die with
# whatever started it (Spotlight's or swaync's service restarting used to switch it off).
. "$(dirname "$(readlink -f "$0")")/../lib/desklib.sh"   # setting: ~/.config/desk/config.toml
# [night_light] in the config: temperature (Kelvin, lower = warmer), from / until (the schedule)
TEMP=$(setting night_light temperature 4500)
FROM=$(setting night_light from 19:00)
UNTIL=$(setting night_light until 07:00)

running() { systemctl --user -q is-active nightlight.service || pgrep -x hyprsunset >/dev/null; }

turn_on() {
    if ! command -v hyprsunset >/dev/null; then
        notify-send -a "Night light" -i dialog-warning "hyprsunset isn't installed" "Install it with: sudo pacman -S hyprsunset"
        exit 1
    fi
    running || systemd-run --user --quiet --collect --unit=nightlight hyprsunset -t "$TEMP"
}

turn_off() {
    systemctl --user stop nightlight.service 2>/dev/null
    pkill -x hyprsunset   # one started some other way
    for _ in $(seq 20); do pgrep -x hyprsunset >/dev/null || break; sleep 0.1; done   # so an "on" right after starts a fresh one
    return 0
}

# is it night by the schedule? (HH:MM compared as numbers; FROM after UNTIL means it spans midnight)
is_night() {
    local now from until
    now=$((10#$(date +%H%M))); from=$((10#${FROM/:/})); until=$((10#${UNTIL/:/}))
    if [ "$from" -gt "$until" ]; then [ "$now" -ge "$from" ] || [ "$now" -lt "$until" ]
    else [ "$now" -ge "$from" ] && [ "$now" -lt "$until" ]; fi
}

case "$1" in
    status) running && printf true || printf false; exit 0 ;;   # no newline: swaync only accepts exactly "true"
    on) turn_on; exit ;;
    off) turn_off; exit ;;
    auto)
        last="${XDG_RUNTIME_DIR:-/tmp}/nightlight.schedule"   # cleared at logout, so login applies
        is_night && want=on || want=off
        [ "$(cat "$last" 2>/dev/null)" = "$want" ] && exit 0
        echo "$want" > "$last"
        "turn_$want"; exit ;;
esac

want=${SWAYNC_TOGGLE_STATE:-$(running && echo false || echo true)}
if [ "$want" = true ]; then turn_on; else turn_off; fi
