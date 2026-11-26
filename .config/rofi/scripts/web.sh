#!/bin/bash
# rofi "Web" mode for the Spotlight launcher: type a search, Enter opens it in the browser.
SEARCH_URL="https://duckduckgo.com/?q="
if [ -n "$1" ]; then
    setsid xdg-open "${SEARCH_URL}$(printf '%s' "$1" | jq -sRr @uri)" >/dev/null 2>&1 &
    exit 0
fi
printf '\0prompt\x1fWeb\n\0message\x1fType a search and press Enter\n'
