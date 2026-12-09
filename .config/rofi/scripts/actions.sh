#!/bin/bash
# Spotlight's Actions tab (rofi script mode). rofi builds every tab the moment Spotlight opens, so
# this prints the list kept from last time at once and refreshes it in the background
# (palette.py --refresh: 14 state checks and the binds, ~0.3 s). Picks go to palette.py.
S="$(dirname "$(readlink -f "$0")")"
SHOWN="$HOME/.cache/palette/shown.txt"
if [ "${ROFI_RETV:-0}" = 0 ] && [ -f "$SHOWN" ]; then
    cat "$SHOWN"
    setsid python3 "$S/palette.py" --refresh </dev/null >/dev/null 2>&1 &
    exit 0
fi
exec python3 "$S/palette.py" "$@"
