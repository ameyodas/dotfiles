#!/usr/bin/env python3
"""Headphone handoff: Bluetooth headphones take the sound when they connect; when they go
away, everything pauses so the music doesn't carry on out of the speakers.

Event-driven (`pactl subscribe`), no polling. Only Bluetooth outputs count, so HDMI or a dock
change nothing. PipeWire moves playing audio to the speakers a few milliseconds before a pause
can land, so while the headphones are the output the speakers are kept muted (only if they
weren't already) and unmuted once the pause is in. Toggle: Spotlight > "Headphone handoff"."""
import json
import os
import subprocess
import time

FLAG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "audio-handoff.muted")  # speakers we muted


def pactl(*args):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def is_bt(name):
    return name.startswith("bluez_output.")


def sinks():
    """{index: name}"""
    try:
        return {str(s["index"]): s["name"] for s in json.loads(pactl("-f", "json", "list", "sinks") or "[]")}
    except ValueError:
        return {}


def muted_by_us():
    try:
        return open(FLAG).read().split()
    except OSError:
        return []


def pause_all():
    subprocess.run(["playerctl", "-a", "pause"], capture_output=True)


def sync_mute(names):
    """Speakers muted while a Bluetooth output is the default; ours unmuted once it isn't
    (after pausing everything, if the headphones are gone rather than switched away from)."""
    default = pactl("get-default-sink")
    ours = muted_by_us()
    if is_bt(default):
        new = [n for n in names if not is_bt(n) and n not in ours and pactl("get-sink-mute", n).endswith("no")]
        for n in new:
            pactl("set-sink-mute", n, "1")
        if new:
            with open(FLAG, "w") as f:
                f.write(" ".join(ours + new))
    elif ours:
        if not any(is_bt(n) for n in names):
            pause_all()
            time.sleep(0.4)                  # let the players' pause land first
        for n in ours:
            pactl("set-sink-mute", n, "0")
        try:
            os.remove(FLAG)
        except OSError:
            pass


def main():
    known = sinks()
    sync_mute(known.values())                # also undoes a mute left by a crash
    sub = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True)
    for line in sub.stdout:
        if "on sink #" not in line and "on server" not in line:
            continue
        idx = line.rsplit("#", 1)[-1].strip() if "#" in line else ""
        if line.startswith("Event 'new' on sink"):
            known = sinks()
            name = known.get(idx, "")
            if is_bt(name):
                pactl("set-default-sink", name)
                for si in json.loads(pactl("-f", "json", "list", "sink-inputs") or "[]"):
                    pactl("move-sink-input", str(si["index"]), name)
            sync_mute(known.values())
        elif line.startswith("Event 'remove' on sink"):
            gone = known.pop(idx, "")
            if is_bt(gone):
                pause_all()
                sync_mute(known.values())
        elif "'change' on server" in line:
            known = sinks()
            sync_mute(known.values())        # picked another output by hand, or the headphones went


if __name__ == "__main__":
    main()
