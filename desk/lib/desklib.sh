# Shared bits for the desk shell scripts (source it: `. "$DESK_HOME/lib/desklib.sh"`).
#   setting SECTION KEY DEFAULT   a value from ~/.config/desk/config.toml, else DEFAULT
# desk/desk exports DESK_HOME and puts itself on PATH, so scripts call each other as `desk NAME`.
DESK_HOME=${DESK_HOME:-$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")}

setting() { python3 "$DESK_HOME/lib/desklib.py" setting "$1" "$2" "$3"; }
