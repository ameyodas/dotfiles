#!/bin/bash
# Shared look for the small rofi menus (ssh, projects, notes), matching the power menu:
# launcher theme, SF Pro rows, Material icons from the Nerd Font, a quiet header line.
#   source menu-lib.sh
#   printf '%s\n' "$(row 󰒋 'Label' 'dim detail')" ... | menu "Header text" [width] [lines]   -> prints the chosen index

ICON_FONT="JetBrainsMono Nerd Font Mono"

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
    printf -v _out '<span font_family="%s" size="14pt" rise="-1pt"%s>%s</span>   %s%s%s' \
        "$ICON_FONT" "$color" "$1" "$s" "${5:-}" "$detail"
}
row() { local r; rowv r "$@"; printf '%s\n' "$r"; }

# menu <header> [width px] [visible lines] [extra rofi args...]   (rows on stdin; prints the chosen index)
menu() {
    local mesg="$1" width="${2:-420}" lines="${3:-10}"; shift $(( $# < 3 ? $# : 3 ))
    rofi -dmenu -i -markup-rows -format i -matching fuzzy -mesg "$mesg" "$@" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str "
            window   { width: ${width}px; }
            mainbox  { children: [ message, inputbar, listview ]; spacing: 2px; padding: 10px; }
            message  { padding: 4px 14px 6px 14px; background-color: transparent; border: 0; }
            textbox  { font: \"SF Pro Text 10\"; text-color: rgba(255, 255, 255, 0.55); background-color: transparent; }
            inputbar { margin: 2px 4px 6px 4px; }
            listview { lines: ${lines}; spacing: 2px; margin: 0; }
            element  { padding: 8px 14px; border-radius: 12px; }
            element-icon { enabled: false; }
            element-text { font: \"SF Pro Text 11\"; vertical-align: 0.5; }
        "
}

# ask <header> <placeholder> [extra rofi args, e.g. -password]   -> prints what was typed
# (a single input box in the same style; exits non-zero on Esc, prints "" on a bare Enter)
ask() {
    local mesg="$1" ph="${2//\"/}"; shift 2
    rofi -dmenu -l 0 -p "" -mesg "$mesg" "$@" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str "
            window   { width: 460px; }
            mainbox  { children: [ message, inputbar ]; spacing: 2px; padding: 10px; }
            message  { padding: 4px 14px 6px 14px; background-color: transparent; border: 0; }
            textbox  { font: \"SF Pro Text 10\"; text-color: rgba(255, 255, 255, 0.55); background-color: transparent; }
            inputbar { margin: 2px 4px 0 4px; }
            entry    { placeholder: \"$ph\"; }
            listview { enabled: false; }
        " < /dev/null
}

note() { notify-send -a "${NOTE_APP:-Menu}" -i "${NOTE_ICON:-dialog-information}" "$1" "${2:-}"; }
