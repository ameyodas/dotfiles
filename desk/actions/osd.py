#!/usr/bin/env python3
"""Volume / brightness keys and short on-screen messages.

Shows them in the dynamic island (island.py) when it is running, otherwise in swayosd as
before (and if swayosd isn't running either, the change still happens, just without a pop-up).
  desk osd volume +5 | -5 | mute
  desk osd brightness +5 | -5
  desk osd message "Blur · On" [icon-name]
"""
import json
import os
import socket
import subprocess
import sys
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "island.sock")
SINK = "@DEFAULT_AUDIO_SINK@"


def island():
    """A socket to the island, or None when it isn't running."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.connect(SOCK)
        return s
    except OSError:
        s.close()
        return None


def out(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def sh(cmd):
    return subprocess.run(["sh", "-c", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    what, arg = argv[0], argv[1]
    isl = island()

    if what == "message":
        icon = argv[2] if len(argv) > 2 else ""
        if isl:
            isl.send(json.dumps({"kind": "message", "text": arg, "icon": icon}).encode())
        elif sh(f"swayosd-client --custom-message {sq(arg)} --custom-icon {sq(icon or 'dialog-information-symbolic')}"):
            sh(f"notify-send -a OSD {sq(arg)}")
        return

    if what == "volume":
        if arg != "mute":                                  # a soft tick (system sounds)
            subprocess.Popen([DESK, "sound", "volume"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not isl:
            swayosd = {"mute": "mute-toggle"}.get(arg, arg)
            fallback = {"mute": "pamixer -t", "+5": "pamixer -i 5", "-5": "pamixer -d 5"}.get(arg, "true")
            sh(f"swayosd-client --output-volume {swayosd} || {fallback}")
            return
        if arg == "mute":
            out("wpctl", "set-mute", SINK, "toggle")
        else:
            out("wpctl", "set-volume", "-l", "1.0", SINK, arg.lstrip("+-") + "%" + arg[0])
        v = out("wpctl", "get-volume", SINK).split()      # Volume: 0.45 [MUTED]
        value = round(float(v[1]) * 100) if len(v) > 1 else 0
        isl.send(json.dumps({"kind": "volume", "value": value, "muted": "[MUTED]" in v}).encode())
        return

    if what == "brightness":
        if not isl:
            fallback = "brightnessctl set " + arg.lstrip("+-") + "%" + arg[0]
            sh(f"swayosd-client --brightness {arg} || {fallback}")
            return
        # -n1: never all the way to black. -m: "device,class,current,percent%,max"
        m = out("brightnessctl", "-m", "-n1", "set", arg.lstrip("+-") + "%" + arg[0]).strip().split(",")
        value = int(m[3].rstrip("%")) if len(m) > 3 else 0
        isl.send(json.dumps({"kind": "brightness", "value": value}).encode())
        return
    sys.exit(__doc__)


def sq(s):
    return "'" + s.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    main(sys.argv[1:])
