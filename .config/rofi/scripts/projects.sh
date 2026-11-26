#!/bin/bash
# Project launcher (Super+O): git repos under ~/dev (= /mnt/data/dev), most recently used first.
# Pick one -> Open in Windsurf · Terminal here · Windsurf + terminal · Files · Copy path.
source "$(dirname "$(readlink -f "$0")")/menu-lib.sh"
NOTE_APP="Projects"; NOTE_ICON="folder-development"
ROOT="$(readlink -f "$HOME/dev")"
EDITOR_CMD="windsurf"

# repos: "<last activity epoch>\t<path>", newest first (.git/index changes on most git activity)
mapfile -t repos < <(
    fd -H -t d '^\.git$' "$ROOT" --max-depth 4 --exclude node_modules 2>/dev/null | while read -r g; do
        g=${g%/}; p=${g%/.git}
        t=$(stat -c %Y "$g/index" 2>/dev/null || stat -c %Y "$g")
        printf '%s\t%s\n' "$t" "$p"
    done | sort -rn | cut -f2)
[ ${#repos[@]} -gt 0 ] || { note "No git projects found under $ROOT"; exit 0; }

rows=()
for p in "${repos[@]}"; do
    rel=${p#"$ROOT"/}; parent=$(dirname "$rel"); [ "$parent" = . ] && parent=""
    head=$(<"$p/.git/HEAD") 2>/dev/null; branch=${head#ref: refs/heads/}; [ "$branch" = "$head" ] && branch=""
    rows+=("$(row 󰊢 "$(basename "$p")" "${parent:+$parent · }${branch:-detached}")")
done

i=$(printf '%s\n' "${rows[@]}" | menu "Projects · ${#repos[@]} repos in ~/dev" 520 10)
[ -n "$i" ] || exit 0
p=${repos[$i]}; name=$(basename "$p")

acts=("$(row 󰨞 'Open in Windsurf')" "$(row 󰆍 'Terminal here')" "$(row 󰨞 'Windsurf + terminal')" "$(row 󰉋 'Show in Files')" "$(row 󰆏 'Copy path' "$p")")
a=$(printf '%s\n' "${acts[@]}" | menu "$name · ${p/#$HOME/\~}" 400 5)
term() { setsid kitty --directory "$p" --title "$name" >/dev/null 2>&1 < /dev/null & }
case "$a" in
    0) setsid "$EDITOR_CMD" "$p" >/dev/null 2>&1 < /dev/null & ;;
    1) term ;;
    2) setsid "$EDITOR_CMD" "$p" >/dev/null 2>&1 < /dev/null & term ;;
    3) setsid dolphin "$p" >/dev/null 2>&1 < /dev/null & ;;
    4) printf '%s' "$p" | wl-copy && note "Copied path" "$p" ;;
esac
