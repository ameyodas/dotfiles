#!/usr/bin/env python3
"""Docker in the tray: an icon that's only there while containers run, and a menu to manage them.

The icon goes "passive" when nothing runs, which waybar's tray hides (show-passive-items is off),
so it simply disappears. It gets an orange dot while a container is unhealthy or restarting.
Click it for:

  every running container, grouped by Compose project:
      open its published ports in the browser, logs, a shell, live stats,
      pause / unpause, restart, stop, copy its name or ID
  a project: logs of all its services, restart or stop the whole project
  stopped containers: start, last logs, remove (asks first)
  stop everything, lazydocker, and a Docker clean-up (tidy --only docker)

It follows `docker events`, so the menu changes the moment a container starts or stops; if the
daemon goes away it hides and checks again every 10 s. Runs as docker-tray.service.

Docker starts on demand (docker.socket: the first `docker` command starts it), so the tray never
calls `docker` itself while the daemon is down: that alone would start it at every login. It asks
systemd instead, which doesn't wake it, and picks Docker up within 10 s once something starts it.
"""
import json
import os
import re
import shlex
import shutil
import subprocess

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AppIndicator3", "0.1")
from gi.repository import AppIndicator3 as AI, Gio, GLib, Gtk  # noqa: E402

def daemon_up():
    """Is dockerd running? Asked of systemd, so it doesn't start Docker through its socket."""
    return subprocess.run(["systemctl", "is-active", "--quiet", "docker.service"]).returncode == 0


ICONS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "icons")
PROJECT = "com.docker.compose.project"
STATE_MARK = {"running": "●", "paused": "‖", "restarting": "↻", "created": "○", "exited": "○", "dead": "✕"}


def label_of(labels, key):
    m = re.search(rf"(?:^|,){re.escape(key)}=([^,]*)", labels or "")
    return m.group(1) if m else ""


def host_ports(ports):
    """'0.0.0.0:5432->5432/tcp, :::5432->5432/tcp' -> [5432] (published TCP ports, once each)."""
    seen = []
    for p in re.findall(r":(\d+)->\d+/tcp", ports or ""):
        if p not in seen:
            seen.append(p)
    return seen


def term(title, *cmd, hold=False):
    """Run a command in a kitty window (the glass terminal)."""
    args = ["kitty", "--class", "docker-tray", "--title", title] + (["--hold"] if hold else []) + list(cmd)
    subprocess.Popen(args, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(text, icon="dialog-warning-symbolic"):
    subprocess.Popen(["notify-send", "-a", "Docker", "-i", icon, "Docker", text],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Tray:
    def __init__(self):
        self.ind = AI.Indicator.new("docker-tray", "docker-tray", AI.IndicatorCategory.APPLICATION_STATUS)
        self.ind.set_icon_theme_path(ICONS)
        self.ind.set_title("Docker")
        self.ind.set_status(AI.IndicatorStatus.PASSIVE)
        self.ind.set_menu(Gtk.Menu())
        self.pending = None
        self.containers = []
        self.refresh()
        self.watch()
        GLib.timeout_add_seconds(60, self.tick)      # keeps "Up 12 minutes" current

    # ── state
    def tick(self):
        if self.containers:
            self.refresh()
        return True

    def soon(self):
        """Many events arrive together (a compose up): refresh once, shortly after."""
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(300, self.refresh)

    def refresh(self):
        self.pending = None
        try:
            if not daemon_up():
                raise OSError("docker isn't running")
            out = subprocess.run(["docker", "ps", "-a", "--format", "{{json .}}"], capture_output=True,
                                 text=True, timeout=10).stdout
            self.containers = [json.loads(l) for l in out.splitlines() if l.strip()]
        except (OSError, subprocess.TimeoutExpired, ValueError):
            self.containers = []
        live = [c for c in self.containers if c["State"] in ("running", "paused", "restarting")]
        trouble = any(c["State"] == "restarting" or "unhealthy" in c["Status"] for c in live)
        self.ind.set_icon_full("docker-tray-alert" if trouble else "docker-tray", "Docker")
        self.ind.set_title(f"Docker: {len(live)} running")
        self.ind.set_status(AI.IndicatorStatus.ACTIVE if live else AI.IndicatorStatus.PASSIVE)
        self.ind.set_menu(self.build(live))
        return False

    def watch(self):
        """Follow container events; if the daemon isn't there, try again in 10 s."""
        if not daemon_up():
            GLib.timeout_add_seconds(10, lambda: (self.refresh(), self.watch()) and False)
            return
        try:
            p = Gio.Subprocess.new(["docker", "events", "--filter", "type=container", "--format", "{{.Action}}"],
                                   Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            GLib.timeout_add_seconds(10, lambda: self.watch() and False)
            return
        self.events = Gio.DataInputStream.new(p.get_stdout_pipe())
        self.events.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_event)

    def on_event(self, stream, res):
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:                               # the daemon stopped
            self.refresh()
            GLib.timeout_add_seconds(10, lambda: (self.refresh(), self.watch()) and False)
            return
        if not line.startswith(("exec_", "top", "attach", "resize")):
            self.soon()
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_event)

    # ── actions
    def docker(self, *args, done=None):
        """docker ARGS in the background; a notification only if it fails."""
        try:
            p = Gio.Subprocess.new(["docker", *args], Gio.SubprocessFlags.STDOUT_SILENCE
                                   | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            notify(e.message)
            return

        def finished(proc, res):
            try:
                _, _, err = proc.communicate_utf8_finish(res)
            except GLib.Error:
                err = ""
            if not proc.get_successful():
                notify(f"docker {' '.join(args[:2])} failed: {(err or '').strip()[:200]}")
            self.soon()
        p.communicate_utf8_async(None, None, finished)

    def confirm(self, text):
        if not shutil.which("zenity"):
            return True
        return subprocess.run(["zenity", "--question", "--title", "Docker", "--text", text,
                               "--ok-label", "Remove", "--cancel-label", "Keep"]).returncode == 0

    def remove(self, c):
        if self.confirm(f"Remove the stopped container <b>{c['Names']}</b>?\n"
                        "Anything written inside it (not in a volume) is lost."):
            self.docker("rm", c["Names"])

    # ── menu
    def build(self, live):
        menu = Gtk.Menu()
        stopped = [c for c in self.containers if c not in live]
        head = f"{len(live)} running" + (f" · {len(stopped)} stopped" if stopped else "")
        self.add(menu, head, None, sensitive=False)
        self.sep(menu)

        projects = {}
        for c in live:
            projects.setdefault(label_of(c["Labels"], PROJECT), []).append(c)
        for proj in sorted(projects, key=lambda p: (p == "", p)):
            if not proj:
                for c in projects[proj]:
                    self.container_item(menu, c)
                continue
            sub = Gtk.Menu()
            for c in projects[proj]:
                self.container_item(sub, c, short=True)
            self.sep(sub)
            self.add(sub, "Logs of every service", lambda *_, p=proj: term(
                f"logs: {p}", "docker", "compose", "-p", p, "logs", "-f", "--tail", "100"))
            self.add(sub, "Restart project", lambda *_, p=proj: self.docker("compose", "-p", p, "restart"))
            self.add(sub, "Stop project", lambda *_, p=proj: self.docker("compose", "-p", p, "stop"))
            self.submenu(menu, f"▣  {proj}  ({len(projects[proj])})", sub)

        if stopped:
            self.sep(menu)
            sub = Gtk.Menu()
            for c in stopped:
                cs = Gtk.Menu()
                self.add(cs, c["Status"], None, sensitive=False)
                self.add(cs, "Start", lambda *_, c=c: self.docker("start", c["Names"]))
                self.add(cs, "Last logs", lambda *_, c=c: term(
                    f"logs: {c['Names']}", "docker", "logs", "--tail", "200", c["Names"], hold=True))
                self.sep(cs)
                self.add(cs, "Remove…", lambda *_, c=c: self.remove(c))
                self.submenu(sub, f"○  {c['Names']}", cs)
            self.submenu(menu, f"Stopped ({len(stopped)})", sub)

        self.sep(menu)
        if live:
            self.add(menu, "Stop all", lambda *_: self.docker("stop", *[c["Names"] for c in live]))
        if shutil.which("lazydocker"):
            self.add(menu, "Open lazydocker", lambda *_: term("lazydocker", "lazydocker"))
        if shutil.which("tidy"):
            self.add(menu, "Clean up Docker…", lambda *_: term("tidy", "tidy", "--only", "docker", hold=True))
        menu.show_all()
        return menu

    def container_item(self, menu, c, short=False):
        name = c["Names"]
        svc = label_of(c["Labels"], "com.docker.compose.service") if short else ""
        mark = "!" if "unhealthy" in c["Status"] else STATE_MARK.get(c["State"], "●")
        sub = Gtk.Menu()
        self.add(sub, f"{c['Status']} · {c['Image']}", None, sensitive=False)
        for port in host_ports(c["Ports"]):
            self.add(sub, f"Open localhost:{port}", lambda *_, p=port: subprocess.Popen(
                ["xdg-open", f"http://localhost:{p}"], start_new_session=True))
        self.sep(sub)
        self.add(sub, "Logs", lambda *_: term(f"logs: {name}", "docker", "logs", "-f", "--tail", "200", name))
        if c["State"] == "running":
            self.add(sub, "Shell", lambda *_: term(f"shell: {name}", "docker", "exec", "-it", name, "sh", "-c",
                                                    "command -v bash >/dev/null && exec bash || exec sh"))
        self.add(sub, "Live stats", lambda *_: term(f"stats: {name}", "docker", "stats", name))
        self.sep(sub)
        if c["State"] == "paused":
            self.add(sub, "Unpause", lambda *_: self.docker("unpause", name))
        else:
            self.add(sub, "Pause", lambda *_: self.docker("pause", name))
        self.add(sub, "Restart", lambda *_: self.docker("restart", name))
        self.add(sub, "Stop", lambda *_: self.docker("stop", name))
        self.sep(sub)
        self.add(sub, "Copy name", lambda *_: subprocess.run(["wl-copy", name]))
        self.add(sub, "Copy ID", lambda *_: subprocess.run(["wl-copy", c["ID"]]))
        title = svc or name
        self.submenu(menu, f"{mark}  {title}" + ("" if short else f"  ·  {c['Image'].split('/')[-1][:28]}"), sub)

    @staticmethod
    def add(menu, text, on, sensitive=True):
        item = Gtk.MenuItem(label=text)
        item.set_sensitive(sensitive and on is not None)
        if on:
            item.connect("activate", on)
        menu.append(item)

    @staticmethod
    def submenu(menu, text, sub):
        item = Gtk.MenuItem(label=text)
        item.set_submenu(sub)
        menu.append(item)

    @staticmethod
    def sep(menu):
        menu.append(Gtk.SeparatorMenuItem())


def main():
    if not shutil.which("docker"):
        return 0                                       # no Docker on this machine: nothing to show
    Tray()
    Gtk.main()


if __name__ == "__main__":
    raise SystemExit(main())
