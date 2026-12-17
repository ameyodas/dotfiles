#!/bin/bash
# Copy text from the screen (Super+X): select a region, its text is OCR'd
# (tesseract, English) and copied to the clipboard; the notification shows a preview.
geom=$(slurp -d 2>/dev/null) || exit 0
[ -n "$geom" ] || exit 0
if ! tesseract --list-langs 2>/dev/null | grep -qx eng; then
    notify-send -a "Copy text" -i dialog-warning "English OCR data is missing" "Install it with: sudo pacman -S tesseract-data-eng"
    exit 1
fi
# upscale 2x first: tesseract is far more accurate on small UI text
text=$(grim -g "$geom" - | magick - -resize 200% png:- | tesseract stdin stdout -l eng --psm 6 2>/dev/null | sed -e 's/[[:space:]]*$//' -e '/^$/N;/^\n$/D')
if [ -z "$(printf '%s' "$text" | tr -d '[:space:]')" ]; then
    notify-send -a "Copy text" -i dialog-information -t 2500 "No text found" "Try selecting a tighter area around the text."
    exit 0
fi
printf '%s' "$text" | wl-copy
preview=$(printf '%s' "$text" | head -c 160 | sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g')
notify-send -a "Copy text" -i edit-copy -t 2500 -h string:x-canonical-private-synchronous:copied "Text copied · $(printf '%s' "$text" | wc -w) words" "$preview"
