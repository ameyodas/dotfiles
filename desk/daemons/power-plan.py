#!/usr/bin/env python3
"""Power plan: what the power mode and caffeine pills' Auto option does. On Auto, the charger decides.

                      power mode on Auto           caffeine on Auto
  plugged in          Performance                  Awake (never sleeps); dims / locks / blanks at 14.5 / 15 / 16 min
  on battery          Balanced                     Off, the usual 4.5 / 5 / 6 min
  low battery         Power saver, screen 60 Hz    Off                    (below [battery] low, 30%)

A pill on one of its own modes (Eco, Bal, Perf; Off, Awake, Always On) is left alone. Auto is a file
in ~/.local/state/desk/auto/ (power, caffeine), so it survives a reboot; the pills' scripts set it and
poke this service (SIGUSR1). Settings: [power_plan] in ~/.config/desk/config.toml. Event-driven
(UPower over D-Bus, Hyprland's event socket for config reloads, which reset the refresh rate); runs
as power-plan.service.

  desk power-plan               the service
  desk power-plan status        the state and what Auto would set
  desk power-plan idle early|late     for hypridle.conf's condition_cmd: exit 0 if these idle timings apply
  desk power-plan idle dim|undim      dim the screen / restore it only if it was dimmed here
"""
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from desklib import DESK, RUNTIME, setting  # noqa: E402

DIR = os.path.join(RUNTIME, "power-plan")
STATE = os.path.join(DIR, "state")      # shell-readable: state=… why=… profile=… caffeine=…
IDLE = os.path.join(DIR, "idle")        # "late" while plugged in; missing = the usual timings
DIMMED = os.path.join(DIR, "dimmed")    # set while the screen is dimmed by `idle dim`
AUTO = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "desk", "auto")

DEFAULTS = {
    "plugged": {"profile": "performance", "caffeine": "awake", "lock": "late"},
    "battery": {"profile": "balanced", "caffeine": "off"},
    "low": {"profile": "power-saver", "caffeine": "off", "hz": 60},
}
WHY = {"plugged": "plugged in", "battery": "on battery", "low": "battery low"}
PP = ["org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles",
      "org.freedesktop.UPower.PowerProfiles", "ActiveProfile"]


def plan(state):
    """The settings for a state: the defaults above, with [power_plan] STATE's keys on top."""
    return {**DEFAULTS[state], **setting("power_plan", state, {})}


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


# ---- the small commands (hypridle and the bar run these; no GTK / D-Bus imports) ----

def idle(arg):
    late = os.path.exists(IDLE)
    if arg == "early":
        sys.exit(1 if late else 0)
    if arg == "late":
        sys.exit(0 if late else 1)
    if arg == "dim":
        os.makedirs(DIR, exist_ok=True)
        if subprocess.run(["brightnessctl", "-q", "-s", "set", "10%"]).returncode == 0:
            open(DIMMED, "w").close()
    elif arg == "undim" and os.path.exists(DIMMED):
        os.remove(DIMMED)
        subprocess.run(["brightnessctl", "-q", "-r"])


# ---- the service ----

class Plan:
    def __init__(self):
        from gi.repository import Gio
        self.Gio = Gio
        self.state = None
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.upower = Gio.DBusProxy.new_sync(bus, 0, None, "org.freedesktop.UPower",
                                             "/org/freedesktop/UPower", "org.freedesktop.UPower", None)
        self.display = Gio.DBusProxy.new_sync(bus, 0, None, "org.freedesktop.UPower",
                                              "/org/freedesktop/UPower/devices/DisplayDevice",
                                              "org.freedesktop.UPower.Device", None)
        for proxy in (self.upower, self.display):
            proxy.connect("g-properties-changed", lambda *_: self.check())

    def prop(self, proxy, name, default):
        v = proxy.get_cached_property(name)
        return v.unpack() if v is not None else default

    def current(self):
        if not self.prop(self.upower, "OnBattery", False):
            return "plugged"
        low = setting("battery", "low", 30)
        return "low" if self.prop(self.display, "Percentage", 100.0) <= low else "battery"

    def check(self, force=False):
        state = self.current()
        if force or state != self.state:
            self.state = state
            self.apply(state)

    def apply(self, state):
        """Set what's on Auto; for the rest, undo only what Auto itself changes (60 Hz, the late lock)."""
        p = plan(state)
        power, caffeine = (os.path.exists(os.path.join(AUTO, n)) for n in ("power", "caffeine"))
        os.makedirs(DIR, exist_ok=True)
        if power and p.get("profile"):
            subprocess.run(["busctl", "--system", "set-property", *PP, "s", p["profile"]], capture_output=True)
        run("pkill", "-RTMIN+11", "-x", "waybar")
        if caffeine and p.get("caffeine"):
            subprocess.run([DESK, "caffeine", p["caffeine"], "plan"], capture_output=True)
        run("pkill", "-RTMIN+8", "-x", "waybar")
        if caffeine and p.get("lock") == "late":
            open(IDLE, "w").close()
        elif os.path.exists(IDLE):
            os.remove(IDLE)
        self.refresh_rate(p.get("hz") if power else None)
        with open(STATE, "w") as f:
            for k, v in (("state", state), ("why", WHY[state]), ("profile", p.get("profile", "")),
                         ("caffeine", p.get("caffeine", ""))):
                f.write(f"{k}={shlex.quote(str(v))}\n")
        print(f"power-plan: {WHY[state]}: {p} (Auto: {'power ' if power else ''}{'caffeine' if caffeine else ''})", flush=True)

    def refresh_rate(self, hz):
        """The built-in screen at `hz` (its own resolution), or back to its preferred mode."""
        try:
            mons = json.loads(run("hyprctl", "monitors", "-j") or "[]")
        except ValueError:
            return
        for m in mons:
            if not m["name"].startswith("eDP"):
                continue
            size = f"{m['width']}x{m['height']}"
            rates = [float(x.split("@")[1].rstrip("Hz")) for x in m["availableModes"] if x.startswith(size + "@")]
            if not rates:
                continue
            target = min(rates, key=lambda r: abs(r - hz)) if hz else max(rates)
            if abs(m["refreshRate"] - target) < 1:
                continue    # already there: a mode switch blanks the screen for a moment
            mode = f"{size}@{target:.2f}" if hz else "preferred"
            run("hyprctl", "eval", f'hl.monitor({{ output = "{m["name"]}", mode = "{mode}", '
                f'position = "{m["x"]}x{m["y"]}", scale = {m["scale"]} }})')

    def watch_hyprland(self):
        """A config reload puts the screen back on its preferred mode: put the plan's back."""
        from gi.repository import GLib
        sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
        if not sig:
            return
        path = os.path.join(RUNTIME, "hypr", sig, ".socket2.sock")
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(path)
        except OSError:
            return
        for line in s.makefile(encoding="utf-8", errors="replace"):
            if line.startswith("configreloaded>>") and self.state:
                GLib.idle_add(lambda: self.refresh_rate(plan(self.state).get("hz")) and False)


def serve():
    from gi.repository import GLib
    try:
        from gi.repository import GLibUnix
        on_signal = GLibUnix.signal_add
    except ImportError:     # older PyGObject
        on_signal = GLib.unix_signal_add
    p = Plan()
    p.check(force=True)
    on_signal(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: p.check(force=True) or True)

    def stop():
        for f in (STATE, IDLE):
            if os.path.exists(f):
                os.remove(f)
        loop.quit()
        return False
    on_signal(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
    on_signal(GLib.PRIORITY_DEFAULT, signal.SIGINT, stop)
    threading.Thread(target=p.watch_hyprland, daemon=True).start()
    loop = GLib.MainLoop()
    loop.run()


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        serve()
    elif args[0] == "idle" and len(args) == 2:
        idle(args[1])
    elif args == ["status"]:
        print(open(STATE).read().strip() if os.path.exists(STATE) else "off (power-plan.service isn't running)")
        print("auto=" + " ".join(n for n in ("power", "caffeine") if os.path.exists(os.path.join(AUTO, n))))
    else:
        sys.exit(__doc__)
