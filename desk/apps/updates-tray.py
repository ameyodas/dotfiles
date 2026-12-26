#!/usr/bin/env python3
"""Updates in the tray: an icon that's only there when updates have waited a week or a restart is due.

Arch has updates every day, so "there are updates" is no news. The icon shows when one from Arch or
Flathub has been waiting for [updates] days (config.toml, 7), or, with an orange dot, when an update
replaced something that only a restart puts to use (the kernel, systemd, glibc, microcode). AUR
packages are counted but never bring it up: one that stopped building would keep it there forever.
Click it for what's waiting, Update now (claw update), Restart, or to hide it until tomorrow.

It looks once a day, and again after pacman changed something; it only reads (checkupdates keeps its
own copy of the package lists), so it never needs a password. Not on a metered connection.
Runs as updates-tray.service. `desk updates-tray --status` prints what it knows.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AppIndicator3", "0.1")
from gi.repository import AppIndicator3 as AI, Gio, GLib, Gtk  # noqa: E402

from desklib import STATE, setting  # noqa: E402
from updates import REBOOT, after  # noqa: E402

ICONS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "updates-tray-icons")
MEMORY = os.path.join(STATE, "updates-tray.json")
INSTALLED = "/var/lib/pacman/local"
DAY = 86400


# ── what's waiting, and what's due ──────────────────────────────────────────
def read(*argv, fine=(0,)):
    """A command's lines, or None when it failed (no network, usually)."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout.splitlines() if p.returncode in fine else None


def waiting():
    """{source: [[name, old, new], …]}; a source that couldn't be asked is left out."""
    found = {}
    for source, argv, fine in (("arch", ["checkupdates", "--nocolor"], (0, 2)), ("aur", ["yay", "-Qua", "--color", "never"], (0, 1))):
        if shutil.which(argv[0]) and (lines := read(*argv, fine=fine)) is not None:
            found[source] = [m.groups() for m in (re.match(r"(\S+) (\S+) -> (\S+)", ln) for ln in lines) if m]
    if shutil.which("flatpak") and (lines := read("flatpak", "remote-ls", "--updates", "--columns=name,application,version")) is not None:
        rows = [(ln.split("\t") + ["", ""])[:3] for ln in lines if ln.strip()]
        found["flatpak"] = [(name or app, "", version) for name, app, version in rows]
    return found


def restart_due():
    """The packages installed since this boot that need a restart to be used."""
    with open("/proc/stat") as f:
        boot = next(int(ln.split()[1]) for ln in f if ln.startswith("btime"))
    due = []
    for entry in os.scandir(INSTALLED):
        name = entry.name.rsplit("-", 2)[0]
        if REBOOT.fullmatch(name):
            try:
                with open(os.path.join(entry.path, "desc"), encoding="utf-8") as f:
                    m = re.search(r"%INSTALLDATE%\n(\d+)", f.read())
            except OSError:             # being replaced right now
                continue
            if m and int(m[1]) > boot:
                due.append(name)
    return sorted(due)


def remember(memory, found, now):
    """Put a fresh look into the memory, with when each update was first there: at the latest look
    without it, so two weeks away count as two weeks."""
    since = memory.get("checked") or now
    before = memory.get("since", {})
    kept = {}
    for source in ("arch", "flatpak", "aur"):
        items = found[source] if source in found else memory.get("waiting", {}).get(source, [])
        found[source] = [list(i) for i in items]
        for i in items:
            key = f"{source}:{i[0]}"
            kept[key] = before.get(key, since)
    return {**memory, "waiting": found, "since": kept, "checked": now}


def oldest(memory, now):
    """How long the longest-waiting one from Arch or Flathub has been there, in days."""
    times = [t for k, t in memory.get("since", {}).items() if not k.startswith("aur:")]
    return (now - min(times)) / DAY if times else 0


def load():
    try:
        with open(MEMORY) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def store(memory):
    os.makedirs(STATE, exist_ok=True)
    with open(f"{MEMORY}.new", "w") as f:
        json.dump(memory, f)
    os.replace(f"{MEMORY}.new", MEMORY)


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# ── the icon ────────────────────────────────────────────────────────────────
class Tray:
    def __init__(self):
        self.memory, self.due = load(), restart_due()
        self.looking, self.pending = False, None
        self.ind = AI.Indicator.new("updates-tray", "updates-tray", AI.IndicatorCategory.SYSTEM_SERVICES)
        self.ind.set_icon_theme_path(ICONS)
        self.ind.set_title("Updates")
        self.ind.set_status(AI.IndicatorStatus.PASSIVE)
        self.ind.set_menu(Gtk.Menu())
        self.net = Gio.NetworkMonitor.get_default()
        # pacman adds and removes folders here; hold on to the monitor or it stops
        self.monitor = Gio.File.new_for_path(INSTALLED).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self.monitor.connect("changed", lambda *_: self.soon())
        self.show()
        GLib.timeout_add_seconds(90, self.tick, True)       # after the login rush
        GLib.timeout_add_seconds(900, self.tick)

    def soon(self):
        """pacman changes many folders in a row: look once, when it's quiet for 10 s."""
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add_seconds(10, self.changed)

    def changed(self):
        self.pending = None
        self.due = restart_due()
        self.show()
        if self.memory.get("since"):        # some were waiting: which of them still are?
            self.look()
        return False

    def tick(self, once=False):
        """Every 15 minutes (a suspended laptop doesn't count long timers): is it a day since the last look?"""
        if time.time() - self.memory.get("checked", 0) > DAY:
            self.look()
        self.show()
        return not once

    def look(self):
        if self.looking or not self.net.get_network_available() or self.net.get_network_metered():
            return
        self.looking = True

        def work():
            found = waiting()
            GLib.idle_add(self.looked, found)
        threading.Thread(target=work, daemon=True).start()

    def looked(self, found):
        self.looking = False
        if "arch" in found:
            self.memory = remember(self.memory, found, time.time())
            store(self.memory)
        self.show()
        return False

    def show(self):
        now = time.time()
        late = oldest(self.memory, now) >= setting("updates", "days", 7)
        there = (late or self.due) and now >= self.memory.get("hidden_until", 0)
        self.ind.set_icon_full("updates-tray-restart" if self.due else "updates-tray", "Updates")
        if there:
            self.ind.set_menu(self.build(now))
        self.ind.set_status(AI.IndicatorStatus.ACTIVE if there else AI.IndicatorStatus.PASSIVE)

    # ── menu
    def build(self, now):
        menu = Gtk.Menu()
        found = self.memory.get("waiting", {})
        everything = [i for source in ("arch", "flatpak", "aur") for i in found.get(source, [])]
        if self.due:
            self.add(menu, f"Restart to use the new {', '.join(self.due[:3])}")
            self.add(menu, "Restart…", self.restart)
            self.sep(menu)
        if everything:
            days = int(oldest(self.memory, now))
            self.add(menu, plural(len(everything), "update") + (f" · waiting for {plural(days, 'day')}" if days else ""))
            named = [i for i in everything if after(i[0])][:6] or everything[:4]
            for name, _, new in named:
                note = after(name)
                self.add(menu, f"    {name}  {new}" + (f"  ·  {note}" if note else ""))
            if len(everything) > len(named):
                self.add(menu, f"    + {len(everything) - len(named)} more")
            self.sep(menu)
            self.add(menu, "Update now", self.update)
        self.add(menu, "Remind me tomorrow", self.hide)
        menu.show_all()
        return menu

    def update(self, *_):
        claw = os.path.expanduser("~/.local/bin/claw")
        subprocess.Popen(["kitty", "--class", "updates-tray", "--title", "Updates", "--hold", claw, "update"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def hide(self, *_):
        self.memory["hidden_until"] = time.time() + DAY
        store(self.memory)
        self.show()

    def restart(self, *_):
        def answered(p, res):
            if p.wait_finish(res) and p.get_successful():
                subprocess.Popen(["systemctl", "reboot"])
        try:
            p = Gio.Subprocess.new(["zenity", "--question", "--title", "Restart", "--text", "Restart now? Open apps close without saving.",
                                    "--ok-label", "Restart", "--cancel-label", "Not now"], Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:              # no zenity, so nobody could say yes
            return
        p.wait_async(None, answered)

    @staticmethod
    def add(menu, text, on=None):
        item = Gtk.MenuItem(label=text)
        item.set_sensitive(on is not None)
        if on:
            item.connect("activate", on)
        menu.append(item)

    @staticmethod
    def sep(menu):
        menu.append(Gtk.SeparatorMenuItem())


def main():
    if sys.argv[1:] == ["--status"]:
        memory = load()
        for source, items in memory.get("waiting", {}).items():
            print(f"{source}: {len(items)}")
        print(f"longest wait: {oldest(memory, time.time()):.1f} days · restart due: {', '.join(restart_due()) or 'no'}")
        return
    if not shutil.which("pacman"):
        return
    tray = Tray()  # noqa: F841 (Gtk.main needs it alive)
    Gtk.main()


if __name__ == "__main__":
    main()
