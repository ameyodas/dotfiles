#!/bin/bash
# Clipboard history picker (Super+V): cliphist in rofi, styled like the launcher.
#   text   -> one clean line (no cliphist ID, whitespace trimmed)
#   images -> thumbnail + "Image · 786×343 · PNG · 65 KiB" (thumbnails cached by ID)
# Enter copies the entry back to the clipboard.
# Run as a rofi script mode:  rofi -modi "clipboard:clipboard.sh" -show clipboard

thumbs="${XDG_CACHE_HOME:-$HOME/.cache}/cliphist-thumbs"

# Started directly (Super+V), not by rofi: open rofi with this script as its mode.
if [ -z "$ROFI_RETV" ]; then
    exec rofi -modi "clipboard:$0" -show clipboard -show-icons \
        -theme ~/.config/rofi/theme.rasi "$@" \
        -theme-str '
            window       { width: 640px; }
            entry        { placeholder: "Search clipboard..."; }
            listview     { lines: 8; spacing: 2px; }
            element      { padding: 8px 12px; spacing: 12px; }
            element-icon { size: 32px; border-radius: 6px; }
            element-text { vertical-align: 0.5; }
        '
fi

if [ -n "$ROFI_INFO" ]; then                    # an entry was picked: ROFI_INFO = cliphist ID
    printf '%s\t\n' "$ROFI_INFO" | cliphist decode | wl-copy
    exit 0
fi

mkdir -p "$thumbs"
find "$thumbs" -type f -mtime +30 -delete 2>/dev/null   # drop thumbnails of old entries
printf '\0prompt\x1fClipboard\n\0markup-rows\x1ftrue\n\0no-custom\x1ftrue\n'

cliphist list | gawk -v thumbs="$thumbs" '
function esc(s) { gsub(/&/, "\\&amp;", s); gsub(/</, "\\&lt;", s); gsub(/>/, "\\&gt;", s); return s }
/^[0-9]+\t<meta http-equiv=/ { next }            # browser copy metadata, not useful
{
    tab = index($0, "\t"); id = substr($0, 1, tab - 1); text = substr($0, tab + 1)
    if (match(text, /^\[\[ binary data ([0-9.]+ [KMG]?i?B) ([a-z0-9]+) ([0-9]+)x([0-9]+) \]\]$/, m)) {
        ext = m[2]; f = thumbs "/" id "." ext
        if (ext ~ /^(png|jpe?g|bmp|webp|gif)$/) {
            if (system("test -s \"" f "\"") != 0)
                system("printf \"%s\\t\\n\" " id " | cliphist decode > \"" f "\"")
            icon = f
        } else icon = "image-x-generic"
        printf "Image  <span alpha=\"55%%\">%s×%s · %s · %s</span>\0icon\x1f%s\x1finfo\x1f%s\n", m[3], m[4], toupper(ext), m[1], icon, id
        next
    }
    gsub(/\t/, " ", text); gsub(/^ +| +$/, "", text)
    if (text == "") next
    printf "%s\0info\x1f%s\n", esc(text), id
}'
