#!/bin/bash
# Voice commands: hold Super+G, say what you want ("night light on", "next wallpaper",
# "open zen", "workspace three"), let go. Hex transcribes it (its HUD shows while you talk,
# nothing gets typed anywhere) and the command palette runs the best match. Unsure matches and
# anything drastic (shut down, restart, log out) open the palette with your words, to confirm.
#   voice.sh start     key pressed
#   voice.sh stop      key released
OSD="$HOME/.config/hypr/scripts/osd.py"
FLAG="${XDG_RUNTIME_DIR:-/tmp}/voice-command.starting"

capture() { hex status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["capture"]["state"])' 2>/dev/null; }

case "$1" in
    start)
        touch "$FLAG"
        if hex dictation start --raw >/dev/null 2>&1; then
            # Hex starts recording a moment after the command returns; a quick tap's "stop"
            # must not overtake it (it would leave Hex recording), so stop waits for this
            for _ in $(seq 20); do [ "$(capture)" = idle ] || break; sleep 0.05; done
        else
            "$OSD" message "Voice commands need Hex running" dialog-warning-symbolic
        fi
        rm -f "$FLAG" ;;
    stop)
        for _ in $(seq 30); do [ -e "$FLAG" ] || break; sleep 0.05; done
        text=$(hex dictation stop --print 2>/dev/null); rc=$?
        [ "$(capture)" = recording ] && hex dictation cancel >/dev/null 2>&1   # never leave it listening
        if [ $rc = 4 ] || [ -z "$text" ]; then
            "$OSD" message "Didn't catch that" dialog-warning-symbolic
        elif [ $rc != 0 ]; then
            "$OSD" message "Hex couldn't transcribe that" dialog-warning-symbolic
        else
            exec "$HOME/.config/rofi/scripts/palette.py" --voice "$text"
        fi ;;
    *) echo "usage: voice.sh start|stop" >&2; exit 1 ;;
esac
