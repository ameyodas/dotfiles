"""Settings and state: sizes, colours, icons, the widget's CSS, and the saved position / lock /
minimised state in ~/.local/state/sysmon-widget.json.  Nothing here needs GTK."""
import json
import os

DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

HOME = os.path.expanduser("~")
DISKS = [("/", "System"), ("/mnt/data", "Data")]      # mount point, label (missing ones are skipped)
HISTORY = 60                                          # seconds of CPU graph
WARN, HOT = 75, 90                                    # % (and °C for temperature)
AMBER, RED = (0.98, 0.72, 0.36), (0.97, 0.42, 0.47)
# ring colours: clear, distinct hues that read well on dark glass (hot values override them)
C_CPU, C_MEM, C_GPU = (0.42, 0.83, 0.98), (0.69, 0.60, 0.99), (0.48, 0.89, 0.71)
WIDTH, PAD = 336, 20
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "sysmon-widget.json")
I_LOCK, I_UNLOCK, I_MIN, I_MAX = "\U0000eae2", "\U0000eae1", "\U0000ea29", "\U0000ea28"

CSS = """
window.sysmon, window.sysmon.background {
  background: none;
  background-color: transparent;
  box-shadow: none;
  border: none;
}
.card {
  background-color: @glass;
  border: 1px solid @border;
  border-radius: var(--r-panel);
  color: @fg;
  font-family: "SF Pro Text";
}
.metric-name { color: @text2; font-size: 12px; font-weight: 500; }
.metric-value { font-family: "SF Pro Display"; font-size: 17px; font-weight: 700; font-feature-settings: "tnum"; }
.metric-unit { color: @text3; font-size: 11px; font-weight: 600; }
.caption { color: @text3; font-size: 11px; font-weight: 600; letter-spacing: 0.4px; font-feature-settings: "tnum"; }
.foot-value { font-size: 12.5px; font-weight: 600; font-feature-settings: "tnum"; }
.foot-sub { color: @text3; font-size: 11px; font-feature-settings: "tnum"; }
.foot-icon { font-family: "tabler-icons"; font-size: 15px; color: @text2; }
.card.mini { border-radius: 999px; }
.card.unlocked { border-color: @text3; }   /* draggable: a brighter outline */
.mini-name { color: @text2; font-size: 11px; font-weight: 600; }
.mini-value { font-size: 12.5px; font-weight: 700; font-feature-settings: "tnum"; }
.mini-values { transition: opacity 150ms ease; }
.card.hover .mini-values { opacity: 0.18; }
/* hover controls: invisible until the pointer is over the card */
button.ctl {
  min-width: 24px; min-height: 24px; padding: 0;
  border-radius: 999px; border: none; box-shadow: none; outline: none;
  background: @selected;
  color: @fg;
  font-family: "tabler-icons"; font-size: 12px;
  opacity: 0;
  transition: opacity 150ms ease, background 150ms ease;
}
.card.hover button.ctl { opacity: 1; }
button.ctl:hover { background: @hover; color: @fg; }
button.ctl.active { background: @selected; color: @fg; }
.hairline { background-color: @line; min-height: 1px; }
"""


def load_state():
    """The saved state on top of the defaults (a missing or broken file just means defaults)."""
    state = {"x": None, "y": 14, "locked": True, "mini": False}
    try:
        with open(STATE) as f:
            state.update(json.load(f))
    except (OSError, ValueError):
        pass
    return state


def save_state(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(state, f)
