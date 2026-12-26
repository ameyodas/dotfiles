#!/bin/bash
# Build the waybar plugin that opens the tray for a few seconds when an icon appears in it.
#   desk tray-reveal     lib/tray-reveal.c -> ~/.local/lib/waybar/tray-reveal.so (setup.sh runs it)
# Without it the bar works as usual: waybar skips a plugin it can't load. The bar picks up a new build
# when it restarts: systemctl --user restart waybar
set -e
src="$(dirname "$(readlink -f "$0")")/../lib/tray-reveal.c"
out="$HOME/.local/lib/waybar/tray-reveal.so"
mkdir -p "$(dirname "$out")"
# shellcheck disable=SC2046 # several flags on purpose
cc -O2 -Wall -Wextra -shared -fPIC -fvisibility=hidden $(pkg-config --cflags gtk+-3.0) -o "$out.new" "$src" $(pkg-config --libs gtk+-3.0)
mv "$out.new" "$out"        # the running bar keeps the file it has loaded
echo "built ${out/#$HOME/\~}"
