#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  Ameyo's dotfiles: interactive setup
#  Takes a fresh Arch Linux install (base system + a user with sudo + network)
#  to the full Hyprland desktop in this repo. Step 2 lets you tick which optional
#  features you want; every later step only does what those choices need.
#  Every step explains itself and asks first, so it is safe to re-run.
#
#    ./setup.sh               walk through every step
#    ./setup.sh --dry-run     show what would happen, change nothing
#    ./setup.sh --yes         accept every default / your saved choices (no questions)
#    ./setup.sh --step 7      run only step 7   (./setup.sh --list shows them)
# ─────────────────────────────────────────────────────────────────────────────
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
BACKUP="$HOME/.dotfiles-backup/$(date +%Y%m%d-%H%M%S)"
CHOICES="${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles-setup/features"   # your ticks, reused on re-runs
DRY=0 YES=0 ONLY=""

# ── optional features ────────────────────────────────────────────────────────
# key | on/off by default | name | what you get
# Packages belong to a feature through "@key" in packages/*.txt; services are listed below.
FEATURES=(
    "capture|on|Screenshots, recording, OCR|Super+S / Print, Super+R, Super+X (OCR), Super+C (colour picker)"
    "clipboard|on|Clipboard manager|Super+V: history with preview, edit, paste, OCR, send to phone"
    "wallpicker|on|Wallpaper picker|Super+W: palette preview, favourites, shuffle, auto-rotate"
    "widget|on|Desktop system widget|CPU / memory / GPU rings on the desktop (Super+Shift+W)"
    "phone|on|KDE Connect|send the clipboard or files to your phone"
    "dictation|on|Hex voice dictation|Super+D hold to talk (AUR; downloads a speech model)"
    "dev|on|Terminal dev tools|tmux (+plugins), Neovim (+plugins), yazi, WezTerm"
    "zen|on|Zen browser|Flatpak, Super+Z"
    "music|on|limusic|music player, Super+M (AUR)"
    "windsurf|on|Windsurf editor|Spotlight's projects open in it (AUR)"
    "overview|on|Workspace overview|Super+Ctrl+Up: all workspaces with live previews (Hyprspace plugin via hyprpm)"
    "sounds|on|System sounds|notifications, volume, screenshots, charger, USB, login (Ocean sound theme)"
    "handoff|on|Headphone handoff|Bluetooth headphones take the sound when they connect; media pauses when they go"
    "digest|on|Notification digest|after Do Not Disturb: one summary of what came in, by app"
    "nightsched|on|Night light schedule|warmer screen from 19:00 to 07:00 (times in desk/actions/night-light.sh)"
    "micawake|on|Stay awake on calls|no dimming, locking or screen-off while an app uses the microphone"
    "powerplan|on|Auto power mode and caffeine|an Auto option on both pills: the charger picks the mode (plugged in: Perf, Awake, locks at 15 min)"
    "corners|on|Hot corners|pointer into a corner: overview (top-left), notifications (top-right), Spotlight (bottom-left)"
    "dockertray|on|Docker tray icon|shows in the tray only while containers run; right-click to manage them"
    "updates|on|Updates icon|shows in the tray when updates have waited a week or a restart is due"
    "shelf|on|Shelf|drag files to the right screen edge to park them, drag them out into any app (Super+K)"
    "downloads|on|Downloads notification|a finished download offers Open, Show in folder and Put on shelf"
    "manul|on|Pallas cat|a small fat pixel cat that lives on workspace 5: walks on your windows, grooms, naps"
    "sddm|on|SDDM login screen|Glass theme like the lock screen; untick if you use another login manager"
    "splash|on|Boot splash|Plymouth: Arch logo while booting (edits GRUB + initramfs, asks first)"
    "gdrive|off|Google Drive mount|rclone at ~/drive, a link to the mount at ~/.drive (needs 'rclone config' first)"
)
# user services that come with a feature (the rest of the desktop's services are always on)
declare -A FEATURE_SERVICES=(
    [clipboard]="clipboard-manager.service clip-actions.service"
    [wallpicker]="wallpaper-picker.service"
    [widget]="sysmon-widget.service"
    [corners]="hot-corners.service"
    [handoff]="audio-handoff.service"
    [digest]="notify-digest.service"
    [nightsched]="nightlight-schedule.timer"
    [micawake]="mic-awake.service"
    [powerplan]="power-plan.service"
    [sounds]="sound-events.service"
    [dockertray]="docker-tray.service"
    [updates]="updates-tray.service"
    [shelf]="shelf.service"
    [downloads]="downloads.service"
    [manul]="manul.service"
    [gdrive]="rclone.service"
)
# the Pallas cat and Spotlight are their own repos (code, launchers, user service); this one only wires them in
MANUL_DIR="${MANUL_DIR:-$HOME/dev/personal/manul}"
MANUL_GIT="https://github.com/ameyodas/manul.git"
SPOTLIGHT_DIR="${SPOTLIGHT_DIR:-$HOME/dev/personal/spotlight}"
SPOTLIGHT_GIT="https://github.com/ameyodas/spotlight.git"
CORE_SERVICES="waybar.service swaync.service swayosd.service hypridle.service battery-notify.service snappy-switcher.service spotlight.service char-picker.service ask-claude.service snippets.service"
SELECTED="" PREVIOUS=""   # PREVIOUS = the ticks saved by an earlier run (empty on a first run)

# ── output helpers ───────────────────────────────────────────────────────────
if [ -t 1 ]; then
    B=$'\e[1m' D=$'\e[2m' R=$'\e[31m' G=$'\e[32m' Y=$'\e[33m' C=$'\e[36m' N=$'\e[0m'
else B="" D="" R="" G="" Y="" C="" N=""; fi
say()  { printf '%s\n' "  $*"; }
ok()   { printf '%s\n' "  ${G}✓${N} $*"; }
warn() { printf '%s\n' "  ${Y}!${N} $*"; }
err()  { printf '%s\n' "  ${R}✗${N} $*" >&2; }
note() { printf '%s\n' "  ${D}$*${N}"; }

# run a command, or just print it with --dry-run
run() {
    if [ "$DRY" = 1 ]; then printf '%s\n' "  ${D}would run:${N} $*"; return 0; fi
    "$@"
}
# same, but silent in --dry-run (for mkdir and other plumbing)
qrun() { [ "$DRY" = 1 ] || "$@"; }

# ask "question" [Y|N]  -> 0 for yes
ask() {
    local q="$1" def="${2:-Y}" hint reply
    [ "$def" = Y ] && hint="[Y/n]" || hint="[y/N]"
    if [ "$YES" = 1 ]; then [ "$def" = Y ]; return; fi
    while true; do
        read -rp "  ${C}?${N} $q $hint " reply </dev/tty || reply=""
        reply=${reply:-$def}
        case "$reply" in [Yy]*) return 0 ;; [Nn]*) return 1 ;; esac
    done
}
# prompt "question" default -> the answer (or the default) on stdout
prompt() {
    local reply=""
    [ "$YES" = 1 ] || read -rp "  ${C}?${N} $1 [$2] " reply </dev/tty
    printf '%s' "${reply:-$2}"
}
pause() { [ "$YES" = 1 ] || [ "$DRY" = 1 ] || read -rp "  ${D}press Enter to continue${N} " _ </dev/tty; }
have() { command -v "$1" >/dev/null 2>&1; }

# ── features ─────────────────────────────────────────────────────────────────
on() { [[ " $SELECTED " == *" $1 "* ]]; }

load_choices() {
    local f key def known
    if [ -f "$CHOICES" ]; then
        SELECTED=$(head -1 "$CHOICES"); PREVIOUS=$SELECTED
        # line 2 lists the features that existed back then; ones added since start at their default
        known=$(sed -n 's/^# known: //p' "$CHOICES")
        [ -n "$known" ] || return 0
        for f in "${FEATURES[@]}"; do
            IFS='|' read -r key def _ <<<"$f"
            [[ " $known " == *" $key "* ]] || { [ "$def" = on ] && SELECTED+=" $key"; }
        done
        SELECTED=${SELECTED# }
        return 0
    fi
    SELECTED=""
    for f in "${FEATURES[@]}"; do IFS='|' read -r key def _ <<<"$f"; [ "$def" = on ] && SELECTED+=" $key"; done
    SELECTED=${SELECTED# }
}

save_choices() {
    qrun mkdir -p "$(dirname "$CHOICES")"
    if [ "$DRY" = 1 ]; then note "would save your choices to ${CHOICES/#$HOME/\~}"
    else printf '%s\n# known: %s\n' "$SELECTED" "$(printf '%s\n' "${FEATURES[@]}" | cut -d'|' -f1 | xargs)" > "$CHOICES"; fi
}

# package list file -> names, keeping only untagged packages and those of ticked features
pkgs() {
    local line name tag
    while IFS= read -r line; do
        line=${line%%#*}
        read -r name tag _ <<<"$line"
        [ -n "$name" ] || continue
        if [[ $tag == @* ]] && ! on "${tag#@}"; then continue; fi
        printf '%s\n' "$name"
    done < "$1"
}

# ── linking helpers ──────────────────────────────────────────────────────────
# link SRC DST: make DST a symlink to SRC. Anything already at DST (that isn't
# this exact link) is moved to $BACKUP first, keeping its path.
link() {
    local src="$1" dst="$2"
    if [ -L "$dst" ] && [ "$(readlink -f "$dst")" = "$(readlink -f "$src")" ]; then
        note "already linked  ${dst/#$HOME/\~}"; return 0
    fi
    if [ -e "$dst" ] || [ -L "$dst" ]; then
        local rel="${dst#$HOME/}"
        qrun mkdir -p "$BACKUP/$(dirname "$rel")"
        qrun mv "$dst" "$BACKUP/$rel"
        warn "$([ "$DRY" = 1 ] && echo "would move" || echo moved) old ${dst/#$HOME/\~} to ${BACKUP/#$HOME/\~}/$rel"
    fi
    qrun mkdir -p "$(dirname "$dst")"
    qrun ln -s "$src" "$dst"
    ok "$([ "$DRY" = 1 ] && echo "would link" || echo linked)  ${dst/#$HOME/\~}"
}

# seed SRC DST: copy a file apps rewrite themselves (a symlink would be replaced).
# An existing different file is backed up first.
seed() {
    local src="$1" dst="$2"
    if [ -f "$dst" ] && cmp -s "$src" "$dst"; then note "same already  ${dst/#$HOME/\~}"; return 0; fi
    if [ -e "$dst" ] || [ -L "$dst" ]; then
        local rel="${dst#$HOME/}"
        qrun mkdir -p "$BACKUP/$(dirname "$rel")"
        qrun cp -a "$dst" "$BACKUP/$rel"
    fi
    qrun mkdir -p "$(dirname "$dst")"
    qrun rm -f "$dst"
    qrun cp "$src" "$dst"
    ok "$([ "$DRY" = 1 ] && echo "would copy" || echo copied)  ${dst/#$HOME/\~}"
}

# ── steps ────────────────────────────────────────────────────────────────────
STEPS=(
    "Check the system"
    "Choose what to install"
    "Update the system and install build tools"
    "Install desktop packages (pacman)"
    "Install AUR packages (yay)"
    "Install Flatpak apps"
    "Link the configs into your home"
    "Apply the theme (GTK, Qt, cursor, fonts)"
    "Wallpaper and colours"
    "Enable system services"
    "Enable desktop services"
    "Shell, git, terminal tools and folders"
)

header() {
    local n="$1"
    printf '\n%s\n' "${B}${C}── Step $n/${#STEPS[@]}: ${STEPS[$((n - 1))]} ${N}${D}$(printf '%.0s─' $(seq 1 $((50 - ${#STEPS[$((n - 1))]}))))${N}"
}

step_1() {
    say "Makes sure this is Arch, you're not root, and the internet works."
    if [ ! -f /etc/arch-release ]; then
        warn "This doesn't look like Arch Linux. Package steps will fail elsewhere."
        ask "Continue anyway?" N || exit 1
    else ok "Arch Linux"; fi
    if [ "$(id -u)" = 0 ]; then err "Run this as your normal user, not root (it uses sudo when needed)."; exit 1; fi
    ok "running as $(id -un)"
    have sudo || { err "sudo is missing. As root: pacman -S sudo, then add yourself to the wheel group."; exit 1; }
    ok "sudo available"
    if curl -fsI --max-time 8 https://archlinux.org >/dev/null 2>&1; then ok "internet works"
    else warn "Couldn't reach archlinux.org. Connect first (nmtui or iwctl), then re-run."; ask "Continue anyway?" N || exit 1; fi
    say ""
    say "Repo:    ${REPO/#$HOME/\~}"
    say "Backups: anything this replaces goes to ${BACKUP/#$HOME/\~}"
}

step_2() {
    say "The desktop itself (Hyprland, bar, notifications, launcher, kitty + fish, theme, wallpaper"
    say "colours, network / bluetooth / audio) is always installed. Pick the extras:"
    local i key def name desc mark input n
    while true; do
        echo
        for i in "${!FEATURES[@]}"; do
            IFS='|' read -r key def name desc <<<"${FEATURES[$i]}"
            on "$key" && mark="${G}[x]${N}" || mark="${D}[ ]${N}"
            printf '   %s %2d  %-28s %s\n' "$mark" $((i + 1)) "$name" "${D}$desc${N}"
        done
        echo
        [ "$YES" = 1 ] && break
        read -rp "  ${C}?${N} Numbers to toggle (e.g. 3 9), a = all, n = none, Enter = continue: " input </dev/tty || input=""
        [ -n "$input" ] || break
        case "$input" in
            a|A) SELECTED=""; for i in "${!FEATURES[@]}"; do SELECTED+=" ${FEATURES[$i]%%|*}"; done ;;
            n|N) SELECTED="" ;;
            *) for n in ${input//,/ }; do
                   [[ $n =~ ^[0-9]+$ ]] && (( n >= 1 && n <= ${#FEATURES[@]} )) || continue
                   key=${FEATURES[$((n - 1))]%%|*}
                   if on "$key"; then SELECTED=$(tr ' ' '\n' <<<"$SELECTED" | grep -vx "$key" | xargs); else SELECTED+=" $key"; fi
               done ;;
        esac
        SELECTED=$(xargs <<<"$SELECTED")
    done
    save_choices
    ok "features: ${SELECTED:-none}"

    # keyboard layout lives in hyprland.lua (linked from the repo)
    local lua="$REPO/.config/hypr/hyprland.lua" cur layout
    cur=$(grep -oP '^local KB_LAYOUT\s*=\s*"\K[^"]*' "$lua" | head -1)
    layout=$(prompt "Keyboard layout (xkb name, e.g. us, gb, de, fr)" "${cur:-us}")
    if [ -n "$layout" ] && [ "$layout" != "$cur" ]; then
        run sed -i "s/^local KB_LAYOUT\s*=\s*\"[^\"]*\"/local KB_LAYOUT = \"$layout\"/" "$lua" && ok "keyboard layout: $layout"
    else ok "keyboard layout: ${cur:-us}"; fi
}

step_3() {
    say "Full system update, plus base-devel and git (needed to build AUR packages) and reflector"
    say "(finds fast download mirrors)."
    if ask "Run 'pacman -Syu' and install base-devel + git + reflector?" Y; then
        run sudo pacman -Syu --needed --noconfirm base-devel git curl reflector
    fi
    # now rather than with the other system files in step 10, so steps 4 and 5 download faster
    say "pacman: colours, 10 downloads at once, the fastest mirrors of one country (again every week),"
    say "and a line after updates that need a restart. Adds one Include line to /etc/pacman.conf."
    ask "Set up pacman like that?" Y || return 0
    local conf="$REPO/system/pacman/reflector.conf" cur country
    cur=$(sed -n 's/^--country //p' "$conf" | tr -d "'")
    country=$(prompt "Mirrors from which country? (a name or code from 'reflector --list-countries')" "$cur")
    if [ "$country" != "$cur" ]; then
        if [[ $country =~ ^[A-Za-z][A-Za-z\ ]*$ ]]; then
            # quoted, because reflector splits the file like a command line ("United Kingdom")
            run sed -i "s/^--country .*/--country '$country'/" "$conf"
        else warn "That isn't a country name; keeping $cur."; fi
    fi
    run sudo "$REPO/system/pacman/install.sh" && ok "pacman set up"
}

# the processor's own security fixes, loaded at boot: the package for this CPU (nothing if it's neither)
ucode() {
    case "$(grep -m1 vendor_id "${CPUINFO:-/proc/cpuinfo}")" in
        *AuthenticAMD*) echo amd-ucode ;;
        *GenuineIntel*) echo intel-ucode ;;
    esac
}

step_4() {
    local list cpu; mapfile -t list < <(pkgs "$REPO/packages/pacman.txt")
    cpu=$(ucode); [ -n "$cpu" ] && list+=("$cpu")
    say "${#list[@]} packages from packages/pacman.txt (grouped and commented there), for the"
    say "desktop and the features you ticked${cpu:+, plus $cpu (security fixes for your processor)}."
    ask "Show the list first?" N && { printf '%s\n' "${list[@]}" | column -c 100 | sed 's/^/    /'; }
    ask "Install them now?" Y || return 0
    run sudo pacman -S --needed --noconfirm "${list[@]}" || return
    # mkinitcpio's microcode hook (there by default) puts it in the boot image
    if [ -n "$cpu" ] && ! grep -qE '^HOOKS=.*\bmicrocode\b' /etc/mkinitcpio.conf 2>/dev/null; then
        warn "$cpu won't load yet: add 'microcode' after 'autodetect' to HOOKS in /etc/mkinitcpio.conf, then: sudo mkinitcpio -P"
    fi
}

step_5() {
    local list; mapfile -t list < <(pkgs "$REPO/packages/aur.txt")
    say "${#list[@]} AUR packages: pywal, SF Pro + Tabler icon fonts, GoogleDot cursor, WhiteSur icons,"
    say "the Alt+Tab switcher, and the AUR apps you ticked."
    if ! have yay; then
        say "yay (the AUR helper) isn't installed yet."
        if ask "Build and install yay?" Y; then
            local tmp; tmp=$(mktemp -d)
            run git clone https://aur.archlinux.org/yay-bin.git "$tmp/yay-bin"
            (cd "$tmp/yay-bin" && run makepkg -si --noconfirm)
            run rm -rf "$tmp"
        else warn "Skipping AUR packages (no yay)."; return 0; fi
    else ok "yay is installed"; fi
    ask "Show the list first?" N && printf '%s\n' "${list[@]}" | sed 's/^/    /'
    ask "Install the AUR packages now?" Y || return 0
    # build with every CPU thread and no -debug packages (step 7 links the rest)
    link "$REPO/.config/pacman" "$HOME/.config/pacman"
    run yay -S --needed --noconfirm "${list[@]}"
}

step_6() {
    local list; mapfile -t list < <(pkgs "$REPO/packages/flatpak.txt")
    [ ${#list[@]} -gt 0 ] || { note "no Flatpak apps for the features you picked"; return 0; }
    say "Flatpak apps: ${list[*]}"
    ask "Install them from Flathub?" Y || return 0
    have flatpak || { warn "flatpak isn't installed (step 4)."; return 0; }
    run flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    run flatpak install --user -y flathub "${list[@]}"
}

step_7() {
    say "Symlinks every config to this repo, so editing either place edits both:"
    say "  .config/*          -> ~/.config/*         (Hyprland, waybar, rofi, swaync, kitty, fish, …)"
    say "  .config/systemd/…  -> ~/.config/systemd/… (one link per unit, so enablement links stay put)"
    say "  desk/              -> ~/.local/share/desk, and the commands desk, walset, tidy, snip, claw in ~/.local/bin"
    say "  .local/share/icons/* -> ~/.local/share/icons/* (tray icons the bar uses by name)"
    say "  Spotlight          -> its own repo (${SPOTLIGHT_DIR/#$HOME/\~}), linked by its install.sh"
    on manul && say "  Pallas cat         -> its own repo (${MANUL_DIR/#$HOME/\~}), linked by its install.sh"
    say "Anything already there is moved to the backup folder, not deleted."
    ask "Create the links?" Y || return 0

    # pushes from this repo are checked for your private details (.githooks/pre-push)
    git -C "$REPO" config core.hooksPath .githooks

    local item name
    for item in "$REPO"/.config/* "$REPO"/.config/.[!.]*; do
        [ -e "$item" ] || continue
        name=$(basename "$item")
        [ "$name" = systemd ] && continue
        link "$item" "$HOME/.config/$name"
    done
    while IFS= read -r -d '' item; do
        link "$item" "$HOME/${item#$REPO/}"
    done < <(find "$REPO/.config/systemd" -type f -print0)
    # the desktop's scripts (desk/): one `desk NAME` command runs them all; the ones you type get their own name
    link "$REPO/desk" "$HOME/.local/share/desk"
    link "$REPO/desk/desk" "$HOME/.local/bin/desk"
    link "$REPO/desk/theme/walset" "$HOME/.local/bin/walset"
    for item in "$REPO"/desk/tools/*; do
        [[ $item == *.py ]] || link "$item" "$HOME/.local/bin/$(basename "$item")"     # *.py: run by other scripts
    done
    # links left from before desk/ (scripts that moved or were merged)
    for item in "$HOME"/.local/bin/{bluetooth-toggle,pkg}; do
        if [ -L "$item" ] && [[ $(readlink "$item") == "$REPO"/* ]] && [ ! -e "$item" ]; then qrun rm "$item"; fi
    done
    # this repo is the only source: drop links into the retired scripts repo (~/dev/personal/scripts),
    # whose scripts now live in desk/ here or were retired
    for item in "$HOME"/.local/bin/*; do
        if [ -L "$item" ] && [[ $(readlink "$item") == */personal/scripts/* ]]; then
            qrun rm "$item"
            ok "$([ "$DRY" = 1 ] && echo "would remove" || echo removed) old link ${item/#$HOME/\~} (retired scripts repo)"
        fi
    done
    for item in "$REPO"/.local/share/icons/*; do link "$item" "$HOME/.local/share/icons/$(basename "$item")"; done

    # wallpapers stay in the repo (wallpapers/): the picker and walset read them from there

    own_repo Spotlight "$SPOTLIGHT_DIR" "$SPOTLIGHT_GIT"
    if on manul; then own_repo "Pallas cat" "$MANUL_DIR" "$MANUL_GIT"; fi
}

# own_repo NAME DIR GIT: something that lives in its own repo (Spotlight, the Pallas cat). Clone it
# if needed, then its install.sh links its command and user service back into that checkout
# (step 11 enables the service).
own_repo() {
    local name="$1" dir="$2" url="$3"
    if [ ! -d "$dir/.git" ]; then
        say "$name lives in its own repo: $url"
        ask "Clone it to ${dir/#$HOME/\~}?" Y || return 0
        run git clone "$url" "$dir" || { warn "couldn't clone it; skipped $name"; return 0; }
    fi
    run "$dir/install.sh" && ok "$name installed from ${dir/#$HOME/\~}"
}

step_8() {
    say "GTK, Qt and cursor settings are copied (not linked): nwg-look, KDE and GTK rewrite"
    say "these files themselves, which would turn a symlink back into a plain file."
    say "  GTK theme Breeze-Dark · icons WhiteSur-dark · cursor GoogleDot-Black 22 · font SF Pro Text 10"
    say "  Also copied: an autostart override that hides nm-applet's tray icon (the Wi-Fi pill has its menu)."
    ask "Apply the theme files?" Y || return 0
    local f
    while IFS= read -r -d '' f; do seed "$f" "$HOME/${f#$REPO/seed/}"; done < <(find "$REPO/seed" -type f -print0)

    # GTK 4 and GTK 3 assets come straight from the installed Breeze theme
    if [ -d /usr/share/themes/Breeze-Dark ]; then
        link /usr/share/themes/Breeze-Dark/gtk-4.0/gtk.css "$HOME/.config/gtk-4.0/gtk.css"
        link /usr/share/themes/Breeze-Dark/assets "$HOME/.config/assets"
    else warn "Breeze-Dark isn't installed (breeze-gtk, step 4); skipped its GTK 4 links."; fi

    # GTK apps that read gsettings (portals, nwg-look) get the same values
    if have gsettings; then
        run gsettings set org.gnome.desktop.interface gtk-theme    'Breeze-Dark'
        run gsettings set org.gnome.desktop.interface icon-theme   'WhiteSur-dark'
        run gsettings set org.gnome.desktop.interface cursor-theme 'GoogleDot-Black'
        run gsettings set org.gnome.desktop.interface cursor-size  22
        run gsettings set org.gnome.desktop.interface font-name    'SF Pro Text 10'
        run gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
        run gsettings set org.gnome.desktop.wm.preferences button-layout ':'   # no min/max/close buttons
        ok "gsettings updated"
    fi
    # KWin's titlebar buttons: none. KDE's GTK sync (kded6, which KDE apps such as Dolphin start in the
    # background) copies these into GTK's button layout every time it starts; empty lists make it write
    # "no buttons" itself, so Zen and Electron apps stay without min/max/close after it runs.
    if have kwriteconfig6; then
        run kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key ButtonsOnLeft ""
        run kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key ButtonsOnRight ""
        ok "KWin titlebar buttons: none (GTK follows)"
    fi
    # The bar's Wi-Fi signal and volume-level icons (WifiLevels font), built from the Nerd Font
    if python3 -c "import fontTools" 2>/dev/null && [ -f /usr/share/fonts/TTF/JetBrainsMonoNerdFontPropo-Regular.ttf ]; then
        run "$REPO/desk/desk" wifi-font >/dev/null && ok "bar icons built (WifiLevels font: Wi-Fi signal, volume levels)"
    else warn "python-fonttools or the JetBrainsMono Nerd Font is missing (step 4); the Wi-Fi and volume icons are missing until you re-run step 8."; fi
    # The waybar plugin that opens the tray for a few seconds when an icon appears in it
    if have cc && pkg-config --exists gtk+-3.0 2>/dev/null; then
        run "$REPO/desk/desk" tray-reveal >/dev/null && ok "tray plugin built (the tray opens when an icon appears)"
    else warn "gcc or GTK 3 is missing (steps 3 and 4); the tray opens on hover only until you re-run step 8."; fi
    if have fc-cache; then run fc-cache -f >/dev/null && ok "font cache refreshed"; fi
}

step_9() {
    say "Picks the wallpaper and generates its colour palette (pywal). The bar, notifications,"
    say "OSD pop-ups, window borders and btop all read these colours, so this is needed before login."
    have wal || { warn "pywal isn't installed (step 5); skipping."; return 0; }
    local walls=() i choice wp
    for f in "$REPO"/wallpapers/*.{jpg,jpeg,png,webp}; do [ -e "$f" ] && walls+=("$f"); done
    [ ${#walls[@]} -gt 0 ] || { warn "No wallpapers in the repo."; return 0; }
    for i in "${!walls[@]}"; do printf '    %2d) %s\n' $((i + 1)) "$(basename "${walls[$i]}")"; done
    choice=$(prompt "Which wallpaper? (1-${#walls[@]})" 1)
    [[ $choice =~ ^[0-9]+$ ]] && (( choice >= 1 && choice <= ${#walls[@]} )) || choice=1
    wp="${walls[$((choice - 1))]}"
    [ -e "$wp" ] || wp="${walls[$((choice - 1))]}"

    qrun mkdir -p "$HOME/.cache/wallpaper"
    if [ "$DRY" = 1 ]; then note "would write ~/.cache/wallpaper/{current_path.txt,hyprlock.conf}"
    else
        printf '%s\n' "$wp" > "$HOME/.cache/wallpaper/current_path.txt"
        printf '$wallpaper = %s\n' "$wp" > "$HOME/.cache/wallpaper/hyprlock.conf"
    fi
    run wal -q -n -i "$wp" && ok "palette generated from $(basename "$wp")"
    # theme-border.py writes the window-border tint, the btop, yazi, lazygit, lazydocker and Zed themes (theme-btop.py, theme-yazi.py, theme-lazy.py, theme-zed.py) and the Qt / GTK colours (theme-qt.py)
    run "$REPO/desk/desk" theme-border >/dev/null && ok "border tint, btop, yazi and Zed themes, Qt / GTK colours generated"
    # the design values every menu, card and panel reads (rofi, GTK widgets, bar, notifications, Alt+Tab)
    run "$REPO/desk/desk" theme-design && ok "menu and panel design values generated"
    on wallpicker && note "Change it any time with Super+W (wallpaper picker)."
}

step_10() {
    local list="NetworkManager bluetooth power-profiles-daemon swayosd-libinput-backend"
    say "System services (need sudo): ${list// /, }$(on sddm && echo ", sddm (login screen)")"
    ask "Enable them?" Y || return 0
    local s
    for s in $list; do run sudo systemctl enable --now "$s.service" && ok "$s"; done
    # Tabler icons: only its regular file, for every user (the login screen runs as sddm)
    run sudo install -Dm 644 "$REPO/system/fontconfig/60-tabler-icons-regular.conf" /etc/fonts/conf.d/60-tabler-icons-regular.conf \
        && ok "Tabler icons: regular file only, system-wide"
    if on sddm; then
        if systemctl is-enabled display-manager.service >/dev/null 2>&1 && ! systemctl is-enabled sddm.service >/dev/null 2>&1; then
            warn "Another login manager is enabled; leaving it. Pick Hyprland in its session menu."
        else
            run sudo systemctl enable sddm.service && ok "sddm (starts on next boot)"
        fi
        if ask "Install the Glass login theme (like the lock screen, follows your wallpaper)?" Y; then
            local t=/usr/share/sddm/themes/glass walls=("$REPO"/wallpapers/*.jpg)
            run sudo install -d "$t" /etc/sddm.conf.d
            run sudo install -m 644 "$REPO"/system/sddm/glass/{Main.qml,metadata.desktop,theme.conf} "$t/"
            run sudo install -m 644 "${walls[0]}" "$t/background.jpg"   # fallback until walset runs
            # SDDM can't read your home, so walset copies the wallpaper + accent here (desk/theme/theme-login.sh)
            run sudo install -d -o "$USER" -g "$(id -gn)" -m 755 /var/lib/dotfiles-login
            run sudo ln -sfn /var/lib/dotfiles-login/theme.conf.user "$t/theme.conf.user"
            run sudo install -m 644 "$REPO/system/sddm/zz-dotfiles.conf" /etc/sddm.conf.d/
            run "$REPO/desk/desk" theme-login && ok "login theme installed"
        fi
    fi
    on splash && setup_splash
}

# Plymouth boot splash: the theme, the initramfs hook, and "quiet splash" on the kernel command line
setup_splash() {
    say "Boot splash: adds the plymouth hook to /etc/mkinitcpio.conf and 'quiet splash' to the"
    say "kernel command line, then rebuilds the initramfs."
    have plymouth-set-default-theme || { warn "plymouth isn't installed (step 4); skipping the boot splash."; return 0; }
    ask "Set up the boot splash?" Y || return 0
    run sudo cp -r "$REPO/system/plymouth/glass" /usr/share/plymouth/themes/
    if ! grep -qE '^HOOKS=.*\bplymouth\b' /etc/mkinitcpio.conf; then
        # right after systemd (or udev), as the Arch wiki says
        run sudo sed -i -E '/^HOOKS=/ s/\b(systemd|udev)\b/\1 plymouth/' /etc/mkinitcpio.conf
    fi
    if [ -f /etc/default/grub ]; then
        local w
        for w in quiet splash; do
            grep -qE "^GRUB_CMDLINE_LINUX_DEFAULT=.*\b$w\b" /etc/default/grub ||
                run sudo sed -i -E "s/^(GRUB_CMDLINE_LINUX_DEFAULT=\"[^\"]*)\"/\1 $w\"/" /etc/default/grub
        done
        run sudo grub-mkconfig -o /boot/grub/grub.cfg
    elif [ -d /boot/loader/entries ]; then
        warn "systemd-boot: add 'quiet splash' to the options line in /boot/loader/entries/*.conf yourself."
    else
        warn "Unknown boot loader: add 'quiet splash' to your kernel command line yourself."
    fi
    run sudo plymouth-set-default-theme -R glass && ok "boot splash set (shows from the next boot)"
}

step_11() {
    local want="$CORE_SERVICES" off="" key
    for key in "${!FEATURE_SERVICES[@]}"; do
        if on "$key"; then want+=" ${FEATURE_SERVICES[$key]}"
        # only features you un-ticked since an earlier run are switched off; a first run never
        # touches services it didn't set up (e.g. an rclone mount you already use)
        elif [[ " $PREVIOUS " == *" $key "* ]]; then off+=" ${FEATURE_SERVICES[$key]}"; fi
    done
    say "Desktop services run inside your Hyprland session (systemd --user):"
    printf '%s\n' $want | sed 's/\.service$//' | paste -sd' ' | fold -s -w 88 | sed 's/^/    /'
    on gdrive && note "rclone.service (Google Drive at ~/drive) needs 'rclone config' before it can mount."
    ask "Enable them?" Y || return 0
    run systemctl --user daemon-reload
    run systemctl --user enable $want && ok "enabled (they start with your next Hyprland login)"
    # features you un-ticked on a re-run: stop their services too
    local s
    for s in $off; do
        if systemctl --user is-enabled "$s" >/dev/null 2>&1; then
            run systemctl --user disable --now "$s" && ok "turned off $s (feature not ticked)"
        fi
    done
}

step_12() {
    say "Login shell, git identity, terminal tool plugins, and the folders the scripts save into."
    if have fish && [ "$(getent passwd "$USER" | cut -d: -f7)" != "$(command -v fish)" ]; then
        ask "Make fish your login shell?" Y && run chsh -s "$(command -v fish)"
    else ok "login shell: $(basename "$(getent passwd "$USER" | cut -d: -f7)")"; fi

    # git identity: written to your own ~/.gitconfig (the repo doesn't ship one)
    if have git; then
        local gname gmail
        gname=$(prompt "Git name" "$(git config --global user.name 2>/dev/null || getent passwd "$USER" | cut -d: -f5 | cut -d, -f1)")
        gmail=$(prompt "Git email" "$(git config --global user.email 2>/dev/null)")
        [ -n "$gname" ] && run git config --global user.name "$gname"
        [ -n "$gmail" ] && run git config --global user.email "$gmail"
        run git config --global init.defaultBranch main
        ok "git: ${gname:-no name} <${gmail:-no email}>, default branch main"
    fi

    if on dev && have tmux; then
        if [ ! -d "$HOME/.tmux/plugins/tpm" ]; then
            if ask "Install the tmux plugin manager and plugins?" Y; then
                run git clone --depth 1 https://github.com/tmux-plugins/tpm "$HOME/.tmux/plugins/tpm"
                run "$HOME/.tmux/plugins/tpm/bin/install_plugins"
            fi
        else ok "tmux plugin manager present"; fi
    fi
    if on dev && have ya; then
        run ya pkg install && ok "yazi plugins installed (.config/yazi/package.toml)"
    fi
    if on dev && have nvim && ask "Install Neovim plugins now (headless, takes a minute)?" N; then
        run nvim --headless "+Lazy! sync" +qa
    fi

    if on overview; then
        if hyprctl plugin list 2>/dev/null | grep -qi hyprspace; then ok "workspace overview plugin loaded"
        elif ! have hyprpm; then warn "hyprpm isn't installed (step 4); skipping the overview plugin."
        elif [ -z "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
            note "Workspace overview: after your first Hyprland login, run"
            note "  hyprpm update && hyprpm add https://github.com/KZDKM/Hyprspace && hyprpm enable Hyprspace"
        elif ask "Build the workspace overview plugin (Hyprspace) now? hyprpm asks for sudo; takes a minute" Y; then
            run hyprpm update
            hyprpm list 2>/dev/null | grep -q Hyprspace || run hyprpm add https://github.com/KZDKM/Hyprspace
            run hyprpm enable Hyprspace && run hyprpm reload -n && run hyprctl reload >/dev/null &&
                ok "workspace overview ready (Super+Ctrl+Up). After Hyprland updates: hyprpm update"
        fi
    fi

    run xdg-user-dirs-update
    local pics vids
    pics=$(xdg-user-dir PICTURES 2>/dev/null || echo "$HOME/Pictures")
    vids=$(xdg-user-dir VIDEOS 2>/dev/null || echo "$HOME/Videos")
    qrun mkdir -p "$pics/Screenshots" "$vids/Recordings" "$HOME/Notes" "$HOME/.local/bin"
    ok "folders ready: Screenshots, Recordings, Notes"
}

finish() {
    printf '\n%s\n' "${B}${G}── Done ─────────────────────────────────────────────────────${N}"
    say "Next:"
    say "  • Reboot, then pick ${B}Hyprland${N} on the login screen."
    say "  • Super+/ shows every shortcut$(on wallpicker && echo ". Super+W changes the wallpaper").$(on widget && echo " Super+Shift+W shows/hides the desktop widget.")"
    on dictation && say "  • Hex dictation downloads its speech model the first time you open it."
    on phone && say "  • Pair your phone in KDE Connect for \"send to phone\"."
    on overview && say "  • Super+Ctrl+Up opens the workspace overview. After a Hyprland update, run 'hyprpm update'."
    on gdrive && say "  • Run 'rclone config' (remote name: gdrive), then: systemctl --user start rclone"
    say "  • Change your extras any time: ./setup.sh --step 2, then steps 4-6 and 11."
    [ -d "$BACKUP" ] && say "  • Replaced files are in ${BACKUP/#$HOME/\~}"
}

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; }

# ── main ─────────────────────────────────────────────────────────────────────
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --yes|-y)  YES=1 ;;
        --step)    ONLY="${2:-}"; shift ;;
        --list)    for i in "${!STEPS[@]}"; do printf '%2d  %s\n' $((i + 1)) "${STEPS[$i]}"; done; exit 0 ;;
        -h|--help) usage; exit 0 ;;
        *) err "unknown option $1"; usage; exit 1 ;;
    esac
    shift
done

printf '%s\n' "${B}${C}"
printf '%s\n' "  ╭────────────────────────────────────────────╮"
printf '%s\n' "  │   Ameyo's dotfiles · Arch + Hyprland setup │"
printf '%s\n' "  ╰────────────────────────────────────────────╯${N}"
[ "$DRY" = 1 ] && warn "dry run: nothing will be changed"
load_choices

if [ -n "$ONLY" ]; then
    [[ $ONLY =~ ^[0-9]+$ ]] && (( ONLY >= 1 && ONLY <= ${#STEPS[@]} )) || { err "no step $ONLY (see --list)"; exit 1; }
    header "$ONLY"; "step_$ONLY"; exit 0
fi

say "This walks through ${#STEPS[@]} steps, from a fresh install to the finished desktop:"
for i in "${!STEPS[@]}"; do printf '    %2d. %s\n' $((i + 1)) "${STEPS[$i]}"; done
say "Each step says what it does and asks first. Ctrl+C stops at any point; re-running is safe."
pause

for i in "${!STEPS[@]}"; do
    n=$((i + 1))
    header "$n"
    if [ "$n" -gt 2 ] && ! ask "Run this step?" Y; then note "skipped"; continue; fi
    "step_$n" || warn "step $n hit an error; you can re-run it with: ./setup.sh --step $n"
done
finish
