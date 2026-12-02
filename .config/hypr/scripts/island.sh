#!/bin/bash
# Dynamic island on / off (island.py). Off is exactly the setup from before the island:
# waybar's centre window title, swayosd pop-ups for volume/brightness, swaync's own pop-ups.
#   island.sh on | off | toggle | status
# While it's on, waybar runs with config-island.jsonc (the normal config minus the centre
# module), through a systemd drop-in that only exists while the island is on.
dropin_dir="$HOME/.config/systemd/user/waybar.service.d"
dropin="$dropin_dir/island.conf"

status() { systemctl --user is-active --quiet island.service && echo on || echo off; }

on() {
    # the unit lives in the dotfiles repo, three levels up from this script (wherever the repo is)
    ln -sfn "$(readlink -f "$(dirname "$(readlink -f "$0")")/../../systemd/user/island.service")" "$HOME/.config/systemd/user/island.service"
    mkdir -p "$dropin_dir"
    printf '%s\n' "# written by ~/.config/hypr/scripts/island.sh on; 'island.sh off' removes it" \
        '[Service]' 'ExecStart=' 'ExecStart=/usr/bin/waybar -c %h/.config/waybar/config-island.jsonc' > "$dropin"
    systemctl --user daemon-reload
    systemctl --user enable --now island.service
    systemctl --user restart waybar.service
}

off() {
    rm -f "$dropin"
    rmdir "$dropin_dir" 2>/dev/null
    systemctl --user stop island.service
    # not `systemctl disable`: that would also delete the unit's symlink into the dotfiles repo
    rm -f "$HOME/.config/systemd/user/graphical-session.target.wants/island.service"
    systemctl --user daemon-reload
    swaync-client -Ir island >/dev/null 2>&1
    systemctl --user restart waybar.service
}

case "$1" in
    on) on ;;
    off) off ;;
    toggle) [ "$(status)" = on ] && off || on ;;
    status) status ;;
    *) echo "usage: island.sh on|off|toggle|status" >&2; exit 1 ;;
esac
