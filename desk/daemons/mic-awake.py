#!/usr/bin/env python3
"""Stay awake on calls: while any app is using the microphone (a Discord, Meet or Zoom call, a
voice note), hold an idle lock, so hypridle doesn't dim, lock, blank or suspend the screen just because
you're talking instead of typing. When the mic is let go, the usual idle timers carry on.

The lock is `systemd-inhibit --what=idle` (hypridle honours logind's idle inhibitors); its reason
names the apps (`systemd-inhibit --list` shows it). Event-driven: `pactl subscribe` says when a
recording stream starts, stops or pauses, and only then does it look. What counts as using the mic
is the privacy pill's rule (lib/devices.py): running recording streams, minus ones reading a speaker's
monitor and level meters. Runs as mic-awake.service.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from devices import mic_users, unique, windows  # noqa: E402

lock = None          # the running systemd-inhibit, while the mic is in use
held_for = None


def update():
    global lock, held_for
    apps = unique(mic_users(windows()))
    if apps and lock and lock.poll() is None and apps == held_for:
        return
    release()
    if apps:
        lock = subprocess.Popen(["systemd-inhibit", "--what=idle", "--mode=block", "--who=Microphone in use",
                                 f"--why={', '.join(apps)} using the microphone", "sleep", "infinity"])
        held_for = apps


def release():
    global lock, held_for
    if lock and lock.poll() is None:
        lock.terminate()
        lock.wait()
    lock = held_for = None


def main():
    while True:                        # pactl subscribe ends if PipeWire restarts: start again
        update()
        sub = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True)
        for line in sub.stdout:
            if "source-output" in line:
                time.sleep(0.25)       # a burst of events per stream: look once it settles
                update()
        sub.wait()
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    finally:
        release()
