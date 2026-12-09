#!/bin/bash
# Spotlight-style launcher (Super+Space), in the normal rofi theme. Tabs:
#   Apps  : applications
#   Calc  : live calculator / converter (rofi-calc + qalculate), answer shown under the
#           search box, Enter copies it:  12*7   80 * 25%   5 ft to cm   20 usd to inr
#           30 °C to °F   100 km/h to mph   1 GB to MB   now to UTC+9
#   Files : files and folders in the home folders (scripts/files.sh), Enter opens
# (Emoji, kaomoji and symbols have their own picker: Super+., hypr/scripts/char-picker.py)
#   Actions: the command palette (scripts/palette.py): toggles with their state, every bind, actions.
#           Type ">" (from Apps) to jump here; Super+Shift+Space opens Spotlight on it.
# Tab order: Apps · Actions · Files · Calc.
# Switch tabs with Shift+Left / Shift+Right (or Ctrl+Tab), or click them.
# Apps are ranked by launches (rofi's history, shared with Start: tap Super, hypr/scripts/start-menu.py),
# and the card sits where Start's does, so typing in Start (which opens this) doesn't move anything.
# Fuzzy matching: zb -> Zen Browser, vsc -> VS Code (best matches first).
# (rofi 2.1's combi mode drops rofi-calc's result, so the calculator gets its own tab.)
# Extra arguments are passed to rofi, e.g.  spotlight.sh -show calc
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
S="$HOME/.config/rofi/scripts"

# tabs: Apps · Actions · Files · Calc (">" from Apps is one tab forward: Actions)
modes="drun"
modes="$modes,actions:$S/actions.sh"   # the palette, printed at once (actions.sh)
modes="$modes,files:$S/files.sh"
compgen -G "/usr/lib/rofi/*calc.so" >/dev/null && modes="$modes,calc"

show=drun
for a in "$@"; do [ "$prev" = "-show" ] && show=$a; prev=$a; done
args=(); skip=0
for a in "$@"; do
    if [ $skip = 1 ]; then skip=0; continue; fi
    if [ "$a" = "-show" ]; then skip=1; continue; fi
    args+=("$a")
done

exec rofi -show "$show" -modes "$modes" \
    -display-drun "Apps" -display-calc "Calc" -display-files "Files" -display-actions "Actions" \
    -drun-display-format "{name}" -show-icons \
    -matching fuzzy -sort -sorting-method fzf \
    -kb-mode-next "Shift+Right,Control+Tab,greater" \
    -calc-command "echo -n '{result}' | wl-copy" \
    -hint-result "" -no-history \
    -hint-welcome "12*7   ·   5 ft to cm   ·   20 usd to inr   ·   30 °C to °F" \
    -theme ~/.config/rofi/theme.rasi "${args[@]}" \
    -theme-str '
        mainbox  { children: [ inputbar, mode-switcher, message, listview, textbox-keys ]; }
        textbox-keys { content: "Enter open  ·  Shift+←/→ tabs  ·  > actions  ·  Esc close"; }
        /* the calculator answer: a big number in a small card under the tabs; Enter copies it */
        message  { margin: 4px 10px 8px 10px; padding: 14px 18px; border-radius: @r-card; background-color: @fill;
                   border: 1px; border-color: @line; }
        textbox  { text-color: @fg; font: "SF Pro Display Medium 16"; }   /* the message box: the answer (or examples) */
    '
