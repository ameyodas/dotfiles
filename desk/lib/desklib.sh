# Shared bits for the desk shell scripts (source it: `. "$DESK_HOME/lib/desklib.sh"`).
#   setting SECTION KEY DEFAULT   a value from ~/.config/desk/config.toml, else DEFAULT
#   is_auto / auto_on / auto_off  a pill's Auto option (power, caffeine), see below
# desk/desk exports DESK_HOME and puts itself on PATH, so scripts call each other as `desk NAME`.
DESK_HOME=${DESK_HOME:-$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")}

setting() { python3 "$DESK_HOME/lib/desklib.py" setting "$1" "$2" "$3"; }

# Auto (desk power-plan): a pill set to Auto has a file here, and the power plan sets it from the charger.
#   is_auto NAME   auto_on NAME   auto_off NAME    (NAME: power, caffeine)
AUTO_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/desk/auto"
is_auto() { [ -e "$AUTO_DIR/$1" ]; }
plan_poke() { systemctl --user is-active -q power-plan.service && systemctl --user kill -s USR1 power-plan.service; return 0; }
auto_on() {
    mkdir -p "$AUTO_DIR" && touch "$AUTO_DIR/$1"
    if systemctl --user is-active -q power-plan.service; then plan_poke; else systemctl --user start power-plan.service; fi
}
auto_off() { is_auto "$1" || return 0; rm -f "$AUTO_DIR/$1"; plan_poke; }
