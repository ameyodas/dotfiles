#!/bin/bash
# Login screen (SDDM "glass" theme) follows the desktop wallpaper: copies the wallpaper and the
# window-border accent to /var/lib/dotfiles-login, which the theme reads through its
# theme.conf.user link. Run by walset; does nothing until setup.sh (step 10) has created that
# folder, because SDDM can't read your home directory.
DIR=/var/lib/dotfiles-login
[ -d "$DIR" ] && [ -w "$DIR" ] || exit 0

wall=$(cat "$HOME/.cache/wallpaper/current_path.txt" 2>/dev/null)
[ -f "$wall" ] || exit 0

ext=${wall##*.}
ext=${ext,,}
install -m 644 "$wall" "$DIR/background.$ext.new" && mv -f "$DIR/background.$ext.new" "$DIR/background.$ext"
find "$DIR" -maxdepth 1 -name 'background.*' ! -name "background.$ext" -delete

# accent = the border tint, rgba(rrggbbaa) -> #rrggbb
accent=$(grep -o -m1 'active_border *= *"rgba([0-9a-fA-F]\{6\}' "$HOME/.cache/wal/colors-hyprland.lua" | tail -c 7)
printf '[General]\nbackground=%s\naccent=#%s\n' "$DIR/background.$ext" "${accent:-ffffff}" >"$DIR/theme.conf.user.new"
chmod 644 "$DIR/theme.conf.user.new"
mv -f "$DIR/theme.conf.user.new" "$DIR/theme.conf.user"
