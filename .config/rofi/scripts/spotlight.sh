#!/bin/bash
# Spotlight-style launcher (Super+Space), in the normal rofi theme. Tabs:
#   Apps  : applications
#   Calc  : live calculator / converter (rofi-calc + qalculate), answer shown under the
#           search box, Enter copies it:  12*7   80 * 25%   5 ft to cm   20 usd to inr
#           30 °C to °F   100 km/h to mph   1 GB to MB   now to UTC+9
#   Files : files and folders in the home folders (scripts/files.sh), Enter opens
#   Emoji : rofi-emoji, Enter copies
#   Web   : type, Enter searches in the browser (scripts/web.sh)
# Switch tabs with Shift+Left / Shift+Right (or Ctrl+Tab), or click them.
# Fuzzy matching: zb -> Zen Browser, vsc -> VS Code (best matches first).
# (rofi 2.1's combi mode drops rofi-calc's result, so the calculator gets its own tab.)
# Extra arguments are passed to rofi, e.g.  spotlight.sh -show calc
S="$HOME/.config/rofi/scripts"

modes="drun"
compgen -G "/usr/lib/rofi/*calc.so" >/dev/null && modes="$modes,calc"
modes="$modes,files:$S/files.sh"
compgen -G "/usr/lib/rofi/*emoji.so" >/dev/null && modes="$modes,emoji"
modes="$modes,web:$S/web.sh"

show=drun
for a in "$@"; do [ "$prev" = "-show" ] && show=$a; prev=$a; done
args=(); skip=0
for a in "$@"; do
    if [ $skip = 1 ]; then skip=0; continue; fi
    if [ "$a" = "-show" ]; then skip=1; continue; fi
    args+=("$a")
done

exec rofi -show "$show" -modes "$modes" \
    -display-drun "Apps" -display-calc "Calc" -display-files "Files" -display-emoji "Emoji" -display-web "Web" \
    -drun-display-format "{name}" -show-icons \
    -matching fuzzy -sort -sorting-method fzf \
    -no-history -calc-command "echo -n '{result}' | wl-copy" \
    -hint-result "= " -hint-welcome "Calculate or convert: 12*7, 5 ft to cm, 20 usd to inr, 30 °C to °F" \
    -theme ~/.config/rofi/theme.rasi "${args[@]}" \
    -theme-str '
        window        { width: 560px; }
        mainbox       { children: [ inputbar, mode-switcher, message, listview ]; }
        entry         { placeholder: "Search..."; }
        mode-switcher { spacing: 6px; margin: 0px 6px 2px 6px; }
        button        { padding: 6px 0px; border-radius: 10px; font: "SF Pro Text 10";
                        text-color: rgba(255, 255, 255, 0.55); background-color: transparent; }
        button selected { background-color: rgba(255, 255, 255, 0.10); text-color: #ffffff; }
        message       { margin: 2px 6px; padding: 10px 12px; border-radius: 12px;
                        background-color: rgba(255, 255, 255, 0.06); }
        textbox       { text-color: #ffffff; font: "SF Pro Display 13"; }
    '
