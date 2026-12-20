#!/bin/bash
# Screenshot to the clipboard + ~/Pictures/Screenshots (Super+S / Print: region, Super+Shift+S / Shift+Print: full monitor). Replaces `hyprshot -m region --clipboard-only`.
#  1. capture the whole screen the instant the shortcut is pressed
#  2. freeze the screen (hyprpicker) so what you select from is exactly that moment
#  3. pick a region, or click a window to take just that window (slurp; its overlay fades in/out,
#     see decoration.lua)
#  4. crop the region out of the capture from step 1 -> saved file + clipboard + notification
# The image is taken before the overlay exists, so the overlay can never be in it.

#   desk screenshot        drag a region, or click a window
#   desk screenshot full   the whole monitor you're on (Super+Shift+S / Shift+Print)

shot=$(mktemp --suffix=.png) || exit 1
dir="$(xdg-user-dir PICTURES 2>/dev/null || echo "$HOME/Pictures")/Screenshots"
mkdir -p "$dir"
out="$dir/Screenshot_$(date +%Y-%m-%d_%H-%M-%S).png"

notify_saved() {
    desk sound screenshot      # shutter (system sounds)
    (
        act=$(notify-send -a Screenshot -i "$out" -A "annotate=Annotate" \
            "Screenshot saved" "Copied to the clipboard and saved to Pictures/Screenshots")
        [ "$act" = annotate ] && swappy -f "$out"
    ) >/dev/null 2>&1 < /dev/null &
    disown
}

if [ "${1:-}" = full ]; then
    rm -f "$shot"
    mon=$(hyprctl monitors -j | jq -r '.[] | select(.focused) | .name')
    grim ${mon:+-o "$mon"} "$out" || exit 1
    wl-copy --type image/png < "$out"
    notify_saved
    exit 0
fi
cleanup() { [ -n "$freeze_pid" ] && kill "$freeze_pid" 2>/dev/null; rm -f "$shot"; }
trap cleanup EXIT

grim "$shot" || exit 1

hyprpicker -r -z >/dev/null 2>&1 &
freeze_pid=$!
sleep 0.1

# the windows you can see (each monitor's workspace, and a special workspace if one is open), most
# recently focused first: a click inside one takes that window, a drag still takes a region
windows() {
    hyprctl clients -j | jq -r --argjson m "$(hyprctl monitors -j)" '
        ([$m[] | .activeWorkspace.id, .specialWorkspace.id] | map(select(. != 0))) as $ws
        | [.[] | select(.mapped and (.hidden | not) and (.workspace.id as $w | $ws | index($w)))]
        | sort_by(.focusHistoryID) | .[] | "\(.at[0]),\(.at[1]) \(.size[0])x\(.size[1]) \(.class)"'
}
geom=$(windows | slurp -d) || exit 0          # Esc / right-click cancels
[ -n "$geom" ] || exit 0

# slurp gives "X,Y WxH" in layout coordinates. grim's full capture starts at the layout's
# top-left corner and uses the highest monitor scale, so shift and scale into image pixels.
read -r s ox oy < <(hyprctl monitors -j | jq -r '"\([.[].scale] | max) \(min_by(.x).x) \(min_by(.y).y)"')
read -r x y w h < <(echo "$geom" | awk -v s="$s" -v ox="$ox" -v oy="$oy" -F'[, x]' \
    '{ printf "%d %d %d %d\n", ($1-ox)*s, ($2-oy)*s, $3*s, $4*s }')

magick "$shot" -crop "${w}x${h}+${x}+${y}" +repage "$out" || exit 1
wl-copy --type image/png < "$out"
# notification with an "Annotate" button: opens the shot in swappy (draw arrows, boxes, text, blur)
trap - EXIT; cleanup
notify_saved
