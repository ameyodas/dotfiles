#!/bin/bash
# Paste into a window: Ctrl+Shift+V in terminals, Ctrl+V elsewhere.
#   desk paste key [address [class]]    press the paste shortcut (the clipboard is already set)
#   desk paste text [address [class]]   paste the text on stdin, then put back what the clipboard had
# The window is the focused one unless an address is given; passing its class saves a lookup.
# text mode also reads two settings from the environment:
#   PASTE_SENSITIVE=1   copy with wl-copy --sensitive, so clipboard history (cliphist) skips it
#   PASTE_LEFT=N        press Left N times after pasting, to put the cursor inside what was pasted
#   PASTE_TYPE=mime     the type of what's on stdin (wl-copy guesses otherwise), e.g. image/png
#   PASTE_KEEP=1        leave it on the clipboard instead of putting back what was there (paste queue)
# Run it right as your own window closes: saving the clipboard and copying (~90 ms) is time
# enough for the app to get the keyboard back before the key press.
#
# Hyprland presses the keys (send_shortcut), with the real keyboard's layout. Not wtype: its virtual
# keyboard gives "v" the key slot of Escape, and apps that match shortcuts by key position
# (Windsurf / VS Code) read its Ctrl+V as Ctrl+Escape (which opens Claude Code there). Text is
# pasted rather than typed for the same reason, and because Chromium apps drop typed emoji.
# Used by the clipboard manager, the character picker, snippets and Ask Claude's Replace.
mode=$1 addr=$2 class=$3
[ -z "$addr" ] && addr=$(hyprctl activewindow -j | jq -r '.address // empty')
[ -z "$addr" ] && exit 0
[ -z "$class" ] && class=$(hyprctl clients -j | jq -r --arg a "$addr" '.[] | select(.address == $a) | .class')
if printf '%s' "$class" | grep -Eqi 'kitty|herdr|wezterm|ghostty|alacritty|foot|konsole'; then
    mods="CTRL SHIFT"
else
    mods="CTRL"
fi
press() { hyprctl dispatch "hl.dsp.send_shortcut({ mods = \"$mods\", key = \"v\", window = \"address:$addr\" })" >/dev/null; }
relock() { "$(dirname "$(readlink -f "$0")")/relock.sh"; }   # send_shortcut leaves the app with Num Lock off

if [ "$mode" = key ]; then
    sleep 0.06                            # the app gets the keyboard back first
    press
    relock
    exit 0
fi

# text: keep what the clipboard had (text, or the first type of anything else, e.g. an image)
old=$(mktemp) type=""
types=$(wl-paste --list-types 2>/dev/null)
if [ -n "$types" ] && [ -z "$PASTE_KEEP" ]; then
    type=$(printf '%s\n' "$types" | grep -m1 '^text/plain' || printf '%s\n' "$types" | head -n1)
    wl-paste --no-newline --type "$type" >"$old" 2>/dev/null
fi
wl-copy ${PASTE_SENSITIVE:+--sensitive} ${PASTE_TYPE:+--type "$PASTE_TYPE"}
press
if [ "${PASTE_LEFT:-0}" -gt 0 ] 2>/dev/null; then
    sleep 0.12                            # the paste lands first
    for _ in $(seq "$PASTE_LEFT"); do
        hyprctl dispatch "hl.dsp.send_shortcut({ mods = \"\", key = \"Left\", window = \"address:$addr\" })" >/dev/null
    done
fi
relock
# the app reads the clipboard after the key press, not on it; clip-actions ignores a copy that doesn't stay
[ -n "$type" ] && { sleep 0.6; wl-copy --type "$type" <"$old"; }
rm -f "$old"
