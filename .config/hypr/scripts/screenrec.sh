#!/bin/bash
# Screen recorder (Super+R): drag a region, or click a screen to record all of it.
# Records to ~/Videos/Recordings (wf-recorder). While recording, a red "● REC m:ss" pill shows on
# waybar - click it, or press Super+R again, to stop.
#   screenrec.sh [toggle|stop|waybar]

dir="$(xdg-user-dir VIDEOS 2>/dev/null || echo "$HOME/Videos")/Recordings"
last="${XDG_RUNTIME_DIR:-/tmp}/screenrec.last"
signal() { pkill -RTMIN+9 -x waybar 2>/dev/null; }      # refresh the bar pill now
pid() { pgrep -x wf-recorder | head -1; }

waybar_json() {
    local p s; p=$(pid)
    if [ -z "$p" ]; then echo '{"text":"","class":"idle"}'; return; fi
    s=$(ps -o etimes= -p "$p" | tr -d ' ')
    printf '{"text":"● REC %d:%02d","class":"recording","tooltip":"Recording · click to stop"}\n' $((s / 60)) $((s % 60))
}

stop() {
    local p f; p=$(pid); [ -n "$p" ] || return 1
    kill -INT "$p"
    for _ in $(seq 50); do kill -0 "$p" 2>/dev/null || break; sleep 0.1; done
    signal
    "$HOME/.config/hypr/scripts/sound.sh" record-stop
    f=$(cat "$last" 2>/dev/null)
    (
        act=$(notify-send -a "Screen recorder" -i video-x-generic -A play=Play -A folder="Show in folder" \
            "Recording saved" "${f/#$HOME/\~}")
        case "$act" in
            play)   xdg-open "$f" ;;
            folder) dolphin --select "$f" ;;
        esac
    ) >/dev/null 2>&1 < /dev/null &
}

start() {
    local geom f
    geom=$(slurp -d -o 2>/dev/null) || exit 0          # Esc cancels; click a screen = full screen
    [ -n "$geom" ] || exit 0
    mkdir -p "$dir"
    f="$dir/Recording_$(date +%Y-%m-%d_%H-%M-%S).mp4"
    echo "$f" > "$last"
    sleep 0.35                                          # let the selection overlay fade out first
    setsid wf-recorder -g "$geom" -f "$f" >/dev/null 2>&1 < /dev/null &
    sleep 0.4
    signal
    if [ -n "$(pid)" ]; then
        "$HOME/.config/hypr/scripts/sound.sh" record-start   # not in the video: wf-recorder records no audio
        notify-send -a "Screen recorder" -i media-record -t 2500 -h string:x-canonical-private-synchronous:recording "Recording…" "Click the red REC pill or press Super+R to stop"
    else
        "$HOME/.config/hypr/scripts/sound.sh" error
        notify-send -a "Screen recorder" -i dialog-error "Couldn't start recording"
    fi
}

case "${1:-toggle}" in
    waybar) waybar_json ;;
    stop)   stop ;;
    *)      if [ -n "$(pid)" ]; then stop; else start; fi ;;
esac
