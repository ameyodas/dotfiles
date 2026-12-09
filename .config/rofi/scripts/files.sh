#!/bin/bash
# rofi "Files" mode for the Spotlight launcher: files and folders in the usual home
# folders (fd, a few levels deep). Shows the name, with the folder dimmed; Enter opens it.
if [ -n "$ROFI_INFO" ]; then
    setsid xdg-open "$ROFI_INFO" >/dev/null 2>&1 &
    exit 0
fi
printf '\0prompt\x1fFiles\n\0markup-rows\x1ftrue\n\0no-custom\x1ftrue\n'
# rofi builds every tab when Spotlight opens, so this prints the list from last time at once and
# rescans the folders in the background for next time (the scan takes ~0.1 s)
LIST="${XDG_CACHE_HOME:-$HOME/.cache}/spotlight-files.txt"
scan() {
    cd "$HOME" || exit 0
    dirs=()
    for d in Desktop Documents Downloads Pictures Videos Music dev dotfiles; do [ -d "$d" ] && dirs+=("$d"); done
    fd . "${dirs[@]}" --max-depth 4 --exclude node_modules --exclude .git --exclude __pycache__ \
       --exclude target --exclude .venv --max-results 8000 2>/dev/null |
    awk -v home="$HOME" '
    function esc(s) { gsub(/&/, "\\&amp;", s); gsub(/</, "\\&lt;", s); gsub(/>/, "\\&gt;", s); return s }
    {
        p = $0; isdir = (p ~ /\/$/); sub(/\/$/, "", p)
        n = split(p, parts, "/"); name = parts[n]; dir = substr(p, 1, length(p) - length(name) - 1)
        ext = tolower(name); if (ext ~ /\./) sub(/.*\./, "", ext); else ext = ""
        if (isdir) icon = "folder"
        else if (ext ~ /^(png|jpe?g|gif|webp|svg|bmp|avif|heic)$/) icon = "image-x-generic"
        else if (ext ~ /^(mp4|mkv|webm|mov|avi)$/) icon = "video-x-generic"
        else if (ext ~ /^(mp3|flac|wav|ogg|m4a|opus)$/) icon = "audio-x-generic"
        else if (ext == "pdf") icon = "application-pdf"
        else if (ext ~ /^(zip|tar|gz|xz|zst|7z|rar)$/) icon = "package-x-generic"
        else if (ext ~ /^(doc|docx|odt|rtf)$/) icon = "x-office-document"
        else if (ext ~ /^(xls|xlsx|ods|csv)$/) icon = "x-office-spreadsheet"
        else icon = "text-x-generic"
        printf "%s  <span alpha=\"50%%\" size=\"small\">~/%s</span>\0icon\x1f%s\x1finfo\x1f%s/%s\n", esc(name), esc(dir), icon, home, p
    }'
}
if [ -n "$FILES_SCAN" ]; then                       # the background rescan
    scan > "$LIST.tmp" && mv "$LIST.tmp" "$LIST"
elif [ -f "$LIST" ]; then
    cat "$LIST"
    FILES_SCAN=1 setsid "$0" </dev/null >/dev/null 2>&1 &
else
    scan | tee "$LIST"
fi
