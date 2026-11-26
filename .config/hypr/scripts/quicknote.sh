#!/bin/bash
# Quick note (Super+Shift+N): type a thought, Enter saves it with a timestamp to ~/Notes/inbox.md.
# The last three notes are shown above the box. Esc cancels.
# Enter on an empty box opens the notes browser: every note, newest first, fuzzy search.
# Pick a note -> Copy · Open link · Edit · Delete (deleted notes go to ~/Notes/.deleted.md).
#   quicknote.sh [browse]
source ~/.config/rofi/scripts/menu-lib.sh
NOTE_APP="Quick note"; NOTE_ICON="accessories-text-editor"

inbox="${QUICKNOTE_INBOX:-$HOME/Notes/inbox.md}"
trash="$(dirname "$inbox")/.deleted.md"
mkdir -p "$(dirname "$inbox")"
[ -f "$inbox" ] || printf '# Inbox\n\nQuick notes (Super+Shift+N), newest at the bottom.\n\n' > "$inbox"

I_NOTE=$'\U000F09ED' I_LINK=$'\U000F0337' I_COPY=$'\U000F018F' I_OPEN=$'\U000F03CC'
I_EDIT=$'\U000F03EB' I_DEL=$'\U000F01B4' I_NEW=$'\U000F0415'
NOTE_RE='^- \*\*[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}\*\* · '

trim() { sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//'; }

# ---------- capture ----------
capture() {
    local recent mesg text
    recent=$(grep -E "$NOTE_RE" "$inbox" | tail -n 3 | sed -E 's/^- \*\*[0-9-]+ ([0-9:]+)\*\* · /\1  /' | esc)
    mesg="${recent:+$recent
}<span alpha=\"70%\">Enter on an empty box shows all notes</span>"

    text=$(rofi -dmenu -l 0 -p "" -mesg "$mesg" \
        -theme ~/.config/rofi/theme.rasi \
        -theme-str '
            window   { width: 520px; }
            mainbox  { children: [ inputbar, message ]; spacing: 2px; padding: 10px; }
            entry    { placeholder: "Quick note… (Enter to save)"; }
            message  { padding: 6px 14px 6px 14px; background-color: transparent; border: 0; }
            textbox  { font: "SF Pro Text 10"; text-color: rgba(255, 255, 255, 0.5); background-color: transparent; }
            listview { enabled: false; }
        ' < /dev/null) || exit 0                      # Esc
    text=$(printf '%s' "$text" | trim)
    [ -n "$text" ] || { browse; exit 0; }            # empty Enter -> browse

    printf -- '- **%s** · %s\n' "$(date '+%Y-%m-%d %H:%M')" "$text" >> "$inbox"
    notify-send -a "Quick note" -i accessories-text-editor -t 2500 "Note saved" "$text"
}

# ---------- browse ----------
# notes as:  line-number <TAB> when <TAB> text   (newest first)
list_notes() {
    RE="$NOTE_RE" awk '
        BEGIN { re = ENVIRON["RE"]; now = systime(); today = strftime("%Y-%m-%d", now); yest = strftime("%Y-%m-%d", now - 86400) }
        $0 ~ re {
            d = substr($0, 5, 10); t = substr($0, 16, 5)
            text = $0; sub(re, "", text)
            split(d, a, "-"); e = mktime(a[1] " " a[2] " " a[3] " 12 00 00")
            if (d == today) w = "today " t
            else if (d == yest) w = "yesterday " t
            else if (now - e < 6 * 86400) w = strftime("%a", e) " " t
            else if (substr(d, 1, 4) == strftime("%Y", now)) w = strftime("%b %-d", e)
            else w = strftime("%b %-d %Y", e)
            print NR "\t" w "\t" text
        }' "$inbox" | sort -t$'\t' -k1,1nr
}

# replace (or with no 3rd arg, delete) line N, but only if it still reads exactly as expected
set_line() {
    local n=$1 tmp
    tmp=$(mktemp "$inbox.XXXXXX")
    OLD="$2" NEW="${3-}" DEL="${3+keep}" awk -v n="$n" '
        NR == n && $0 == ENVIRON["OLD"] { found = 1; if (ENVIRON["DEL"] == "") next; print ENVIRON["NEW"]; next }
        { print }
        END { exit !found }' "$inbox" > "$tmp" && mv "$tmp" "$inbox" || { rm -f "$tmp"; return 1; }
}

note_actions() {   # line-number when text
    local n=$1 when=$2 text=$3 line url acts ids j new
    line=$(sed -n "${n}p" "$inbox")
    url=$(grep -oE '(https?://|www\.)[^[:space:]<>"]+' <<<"$text" | head -1)
    acts=("$(row "$I_COPY" 'Copy')"); ids=(copy)
    [ -n "$url" ] && { acts+=("$(row "$I_OPEN" 'Open link' "$url")"); ids+=(open); }
    acts+=("$(row "$I_EDIT" 'Edit')" "$(row "$I_DEL" 'Delete' '' '#ed5f6e')"); ids+=(edit delete)

    j=$(printf '%s\n' "${acts[@]}" | menu "$(esc_s "$text") · $when" 460 ${#acts[@]}) || return 0
    [ -n "$j" ] || return 0
    case "${ids[$j]}" in
        copy)   printf '%s' "$text" | wl-copy && note "Note copied" "$text"; exit 0 ;;
        open)   [[ $url == www.* ]] && url="https://$url"
                setsid xdg-open "$url" >/dev/null 2>&1 < /dev/null & exit 0 ;;
        edit)   new=$(ask "Edit note · $when" "Note text" -filter "$text") || return 0
                new=$(printf '%s' "$new" | trim)
                [ -n "$new" ] && [ "$new" != "$text" ] || return 0
                set_line "$n" "$line" "${line%%\*\* · *}** · $new" || note "Couldn't edit" "inbox.md changed meanwhile, try again" ;;
        delete) if set_line "$n" "$line"; then
                    printf '%s\n' "$line" >> "$trash"
                    note "Note deleted" "Kept a copy in ~/Notes/.deleted.md"
                else note "Couldn't delete" "inbox.md changed meanwhile, try again"; fi ;;
    esac
}

browse() {
    local notes rows i r n when text
    while :; do
        mapfile -t notes < <(list_notes)
        rows=(); rowv r "$I_NEW" 'New note'; rows+=("$r")
        for x in "${notes[@]}"; do
            IFS=$'\t' read -r n when text <<<"$x"
            if [[ $text =~ (https?://|www\.) ]]; then rowv r "$I_LINK" "$text" "$when"; else rowv r "$I_NOTE" "$text" "$when"; fi
            rows+=("$r")
        done
        i=$(printf '%s\n' "${rows[@]}" | menu "Notes · ${#notes[@]} · newest first · ~/Notes/inbox.md" 560 10) || return 0
        [ -n "$i" ] || return 0
        if [ "$i" = 0 ]; then capture; return 0; fi
        IFS=$'\t' read -r n when text <<<"${notes[$((i - 1))]}"
        note_actions "$n" "$when" "$text"        # Esc there comes back to this list
    done
}

case "${1:-}" in
    browse) browse ;;
    *)      capture ;;
esac
