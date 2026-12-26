#!/bin/bash
# Copy this folder's files into /etc (root reads them there, so they're copies, not links), add one
# Include line to /etc/pacman.conf, and turn on the weekly mirror refresh. Run it again after changing
# one of them (`desk --check` says when a copy is out of date):
#   sudo system/pacman/install.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run it with sudo: sudo $0"; exit 1; }
cd "$(dirname "$(readlink -f "$0")")"

# the file as it was before this repo, kept once
keep() { [ ! -f "$1" ] || [ -e "$1.before-dotfiles" ] || cp -a "$1" "$1.before-dotfiles"; }

install -Dm 644 zz-dotfiles.conf /etc/pacman.d/zz-dotfiles.conf
install -Dm 755 after-update /usr/local/lib/dotfiles/after-update
install -Dm 644 zz-after-update.hook /etc/pacman.d/hooks/zz-after-update.hook

# at the end of [options], right before the first repo: there it wins over the lines above it
if ! grep -q '^Include = /etc/pacman.d/zz-dotfiles.conf' /etc/pacman.conf; then
    keep /etc/pacman.conf
    new=$(mktemp)
    awk '/^\[/ && $0 !~ /^\[options\]/ && !done { print "Include = /etc/pacman.d/zz-dotfiles.conf\n"; done = 1 } { print }' /etc/pacman.conf > "$new"
    pacman-conf --config "$new" >/dev/null      # only a file pacman can read replaces it
    cat "$new" > /etc/pacman.conf
    rm "$new"
fi
echo "pacman: colours, $(pacman-conf ParallelDownloads) downloads at once, and the check after updates"

if command -v reflector >/dev/null; then
    keep /etc/xdg/reflector/reflector.conf
    keep /etc/pacman.d/mirrorlist
    install -Dm 644 reflector.conf /etc/xdg/reflector/reflector.conf
    systemctl enable --now reflector.timer
    echo "mirrors: measuring the fastest ones now (up to a minute), then every week"
    systemctl start reflector.service || echo "mirrors: that didn't work; the old list stays (journalctl -u reflector)"
else
    echo "mirrors: reflector isn't installed (sudo pacman -S reflector), so the list stays as it is"
fi
