#!/bin/bash
# The shared rofi menus (Wi-Fi, Bluetooth, sound, SSH, window, hidden windows, notes, power, phone).
# Their look is rofi/theme.rasi, from the desktop's design values (desk/theme/theme-design.py);
# this adds the rows (SF Pro label, Tabler icon, a dim detail), a quiet header line, the size, and
# the place: menus opened from a bar pill (MENU_FROM_BAR=1, set in waybar's config) drop down
# under it; everything else sits where Spotlight does.
#   source menu-lib.sh
#   printf '%s\n' "$(row <glyph> 'Label' 'dim detail')" ... | menu "Header text" [quick|search|px] [lines]
#       -> prints the chosen index

ICON_FONT="tabler-icons"

esc() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }
esc_s() { local s=${1//&/&amp;}; s=${s//</&lt;}; printf '%s' "${s//>/&gt;}"; }   # same, for one string (no sed)

# row <icon> <label> [dim detail] [icon colour] [raw markup shown right after the label, e.g. a status dot]
# rowv VAR <same args>  does the same into a variable, without a subshell (for long lists)
rowv() {
    local -n _out=$1; shift
    local color="" detail="" s
    [ -n "$4" ] && color=" foreground=\"$4\""
    if [ -n "$3" ]; then s=${3//&/&amp;}; s=${s//</&lt;}; s=${s//>/&gt;}; detail="  <span alpha=\"50%\" size=\"small\">$s</span>"; fi
    s=${2//&/&amp;}; s=${s//</&lt;}; s=${s//>/&gt;}
    printf -v _out '<span font_family="%s" size="13.2pt" rise="-1464"%s>%s</span>   %s%s%s' \
        "$ICON_FONT" "$color" "$1" "$s" "${5:-}" "$detail"
}
row() { local r; rowv r "$@"; printf '%s\n' "$r"; }

# width: "quick" (short action menus) or "search" (lists you type into), from the design values
_width() {
    case $1 in
        quick|search) local v; v=$(grep -oP "w-$1:\s*\K[0-9]+" ~/.cache/theme/rofi.rasi 2>/dev/null)
                      [ -n "$v" ] && echo "$v" || { [ "$1" = quick ] && echo 440 || echo 680; } ;;
        *) echo "${1:-440}" ;;
    esac
}

# where it goes: under the bar pill that opened it (MENU_FROM_BAR=1), else the theme's spot
_place() {
    [ -n "$MENU_FROM_BAR" ] || return 0
    local w=$1 cx mx mw x
    # pointer and monitor in one hyprctl call (each call costs ~20 ms before the menu can show)
    read -r cx mx mw < <(hyprctl -j --batch 'cursorpos ; monitors' 2>/dev/null | jq -rs \
        '(.[0].x | floor) as $c | (.[1][] | select(.focused)) | "\($c) \(.x) \((.width / .scale) | floor)"')
    [ -n "$cx" ] && [ -n "$mw" ] || return 0
    x=$(( cx - mx - w / 2 ))
    (( x > mw - w - 10 )) && x=$(( mw - w - 10 ))
    (( x < 10 )) && x=10
    printf 'window { location: north west; anchor: north west; x-offset: %dpx; y-offset: @bar-gap; }' "$x"
}

# bar menus drop down from the bar: switch the "rofi slides from the top" rule on while one is
# open (hypr/modules/decoration.lua), off again once it has slid away
_bar_anim() {
    [ -n "$MENU_FROM_BAR" ] || return 0
    if [ "$1" = on ]; then          # in the background: rofi takes longer than this to appear
        hyprctl dispatch 'function() rofi_from_bar:set_enabled(true) end' >/dev/null 2>&1 &
    else
        (sleep 0.4; hyprctl dispatch 'function() rofi_from_bar:set_enabled(false) end' >/dev/null 2>&1) &
    fi
}

# menu <header> [quick|search|px] [visible lines] [extra rofi args...]   (rows on stdin; prints the chosen index)
# pick <same>   the same list without a search box, for short menus (power, Wi-Fi, Bluetooth, sound, window, ...)
menu() { _menu "message, inputbar, listview" "$@"; }
pick() { _menu "message, listview" "$@"; }
_menu() {
    local parts="$1" mesg="$2" w lines="${4:-10}" out; w=$(_width "${3:-quick}"); shift $(( $# < 4 ? $# : 4 ))
    # -no-custom: Enter only picks a row. Without it, text that matches nothing (or Ctrl+Enter)
    # came back as -1, and ${rows[-1]} in the caller is the LAST row (the window menu's Close).
    # Anything that isn't a row index counts as cancelled, to be safe.
    _bar_anim on
    out=$(rofi -dmenu -i -no-custom -markup-rows -format i -matching fuzzy -mesg "$mesg" "$@" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str "
            window   { width: ${w}px; }
            mainbox  { children: [ $parts ]; }
            listview { lines: ${lines}; }
            element-icon { enabled: false; }
            $(_place "$w")
        ")
    local rc=$?
    _bar_anim off
    (( rc == 0 )) || return 1
    [[ $out =~ ^[0-9]+$ ]] || return 1
    printf '%s\n' "$out"
}

# ask <header> <placeholder> [extra rofi args, e.g. -password]   -> prints what was typed
# (a single input box in the same style; exits non-zero on Esc, prints "" on a bare Enter)
ask() {
    local mesg="$1" ph="${2//\"/}" w rc; w=$(_width quick); shift 2
    _bar_anim on
    rofi -dmenu -l 0 -p "" -mesg "$mesg" "$@" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str "
            window   { width: ${w}px; }
            mainbox  { children: [ message, inputbar ]; }
            inputbar { margin: 2px 4px 0 4px; }
            entry    { placeholder: \"$ph\"; }
            listview { enabled: false; }
            $(_place "$w")
        " < /dev/null
    rc=$?
    _bar_anim off
    return $rc
}

# confirm <question> <glyph> <action label>   -> succeeds when the action is picked
# The one second step for what can't be undone (shut down, close a window, forget a network,
# delete a note): the action again in red, or Cancel. Esc and typing nothing back out too.
confirm() {
    local i
    i=$(printf '%s\n' "$(row "$2" "$3" '' '#ed5f6e')" "$(row $'\ueb77' 'Cancel')" | pick "$1" quick 2)
    [ "$i" = 0 ]
}

note() { notify-send -a "${NOTE_APP:-Menu}" -i "${NOTE_ICON:-dialog-information}" "$1" "${2:-}"; }
