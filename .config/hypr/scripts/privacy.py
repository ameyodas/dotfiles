#!/usr/bin/env -S python3 -I
"""Waybar privacy pill: shown only while an app is using the camera, the screen or the microphone.
One pill with a glyph for each (camera, screen share, mic, in that order; Tabler icons)
whose colour is the most sensitive one in use: camera green, then screen share blue, then mic
red-orange (grey while muted, with a crossed-out mic). The colours are in waybar/style.css, by class.
Tooltip: which app uses what. Click: mute / unmute the mic.

Event-driven, no polling: `pactl subscribe` says when a recording stream starts or stops, an
inotify watch on /dev/video* says when a camera device is opened or closed, and Hyprland's
`screencast` event says when the screen starts or stops being captured. Only then does it look:
  mic     PipeWire's recording streams, minus paused ones, ones reading a speaker's monitor (audio
          visualisers, recording system sound) and volume meters
  camera  which processes have /dev/video* open (apps often open the webcam directly, without
          PipeWire); if it's PipeWire itself, the PipeWire video stream's app
  share   whoever reads the screen-share portal's (xdph) PipeWire stream, or Hyprland's screencast
          event for other captures. Hyprland reports a share as stopped while the screen is still
          (no new frames to copy), so a stop is only believed after 3 s, and while the portal stream
          is still connected the chip stays (checked every 3 s only in that case).
          Your own Super+R recording (wf-recorder) has the red REC pill already, so it isn't repeated
App names: the Hyprland window the process belongs to, else the process name (Flatpak apps:
their app id). Runs for as long as waybar does; prints one JSON line whenever what it shows changes.
"""
import ctypes
import glob
import html
import json
import os
import select
import socket
import struct
import subprocess
import time

# Tabler icons (the desktop's icon set): microphone, microphone-off, video, screen-share
MIC, MIC_OFF, CAM, SHARE = "\ueaf0", "\ued16", "\ued22", "\ued18"
# 120% of the bar's 13px text and nudged down to its middle, like every icon in the bar; spaced by a
# narrow gap in the bar's own font
ICON = '<span font_family="tabler-icons" size="120%" rise="-1298">{}</span>'
GAP = '<span letter_spacing="4096"> </span>'
HOLD = 3          # seconds a screen-share "stopped" has to last before the chip goes
METERS = {"org.PulseAudio.pavucontrol", "com.saivert.pwvucontrol"}   # level meters, not recording


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def windows():
    """pid -> a readable app name, from Hyprland's windows."""
    try:
        clients = json.loads(run("hyprctl", "clients", "-j") or "[]")
    except ValueError:
        return {}
    names = {}
    for c in clients:
        cls = (c.get("class") or c.get("initialClass") or "").split(".")[-1]
        if c.get("pid") and cls:
            names[c["pid"]] = cls[:1].upper() + cls[1:]
    return names


def comm(pid):
    try:
        return open(f"/proc/{pid}/comm").read().strip()
    except OSError:
        return ""


def ppid(pid):
    try:
        return int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def app_name(pid, wins, fallback=""):
    """The window this process belongs to (walking up its parents), else its own name."""
    p = pid
    for _ in range(12):
        if p in wins:
            return wins[p]
        p = ppid(p)
        if p <= 1:
            break
    return fallback or comm(pid) or "an app"


def stream_app(props, wins):
    """A readable name for the app behind a PipeWire stream. Flatpak apps (Discord...) report a pid
    from inside their sandbox, which means nothing out here: name them by their app id instead."""
    sandboxed = props.get("pipewire.access.portal.app_id") or props.get("application.flatpak.id") or ""
    if sandboxed:
        return sandboxed.split(".")[-1]
    try:
        pid = int(props.get("application.process.id", 0))
    except ValueError:
        pid = 0
    fallback = props.get("application.process.binary") or props.get("application.name") or props.get("node.name") or ""
    return app_name(pid, wins, fallback) if pid else (fallback or "an app")


def mic_users(wins):
    try:
        sources = {s["index"]: s["name"] for s in json.loads(run("pactl", "-f", "json", "list", "sources") or "[]")}
        outs = json.loads(run("pactl", "-f", "json", "list", "source-outputs") or "[]")
    except ValueError:
        return []
    names = []
    for o in outs:
        props = o.get("properties", {})
        if o.get("corked") or sources.get(o.get("source"), "").endswith(".monitor"):
            continue
        if props.get("application.id") in METERS or props.get("media.name") == "Peak detect":
            continue
        names.append(stream_app(props, wins))
    return names


def pipewire_camera_apps():
    """App names of the PipeWire video streams that are running (a camera shared via PipeWire)."""
    try:
        objs = json.loads(run("pw-dump") or "[]")
    except ValueError:
        return []
    names = []
    for o in objs:
        info = o.get("info") or {}
        props = info.get("props") or {}
        if props.get("media.class") == "Stream/Input/Video" and info.get("state") == "running":
            names.append(props.get("application.name") or props.get("node.name") or "an app")
    return names


def camera_users(wins):
    me, names = os.getuid(), []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            if os.stat(f"/proc/{p}").st_uid != me:
                continue
            fds = os.listdir(f"/proc/{p}/fd")
        except OSError:
            continue
        for f in fds:
            try:
                if os.readlink(f"/proc/{p}/fd/{f}").startswith("/dev/video"):
                    break
            except OSError:
                pass
        else:
            continue
        if comm(p) in ("pipewire", "wireplumber"):
            names += pipewire_camera_apps() or ["an app (through PipeWire)"]
        else:
            names.append(app_name(int(p), wins))
    return names


def share_users(wins):
    """Apps reading the screen-share portal's (xdph) PipeWire video stream."""
    try:
        objs = json.loads(run("pw-dump") or "[]")
    except ValueError:
        return []
    nodes = {o["id"]: (o.get("info") or {}).get("props") or {} for o in objs if o.get("type", "").endswith(":Node")}
    portal = {i for i, p in nodes.items() if p.get("media.class") == "Video/Source"
              and any("desktop-portal" in str(p.get(k, "")) or str(p.get(k, "")).startswith("xdph")
                      for k in ("node.name", "application.name"))}
    names = []
    for o in objs:
        info = o.get("info") or {}
        if o.get("type", "").endswith(":Link") and info.get("output-node-id") in portal:
            names.append(stream_app(nodes.get(info.get("input-node-id"), {}), wins))
    return names


def recording_myself():
    return bool(run("pgrep", "-x", "wf-recorder").strip())


def mic_muted():
    return run("pactl", "get-source-mute", "@DEFAULT_SOURCE@").strip().endswith("yes")


def unique(names):
    return list(dict.fromkeys(names))


class Parts:
    """What each device shows. Each part is only looked at again when its own event says it changed."""

    def __init__(self):
        self.mic, self.muted, self.cam, self.share = [], False, [], []
        self.casting = False                      # Hyprland's last screencast event
        self._wins = None

    def wins(self):
        if self._wins is None:
            self._wins = windows()
        return self._wins

    def update(self, mic=False, cam=False, share=False):
        self._wins = None
        if mic:
            self.mic = unique(mic_users(self.wins()))
            self.muted = bool(self.mic) and mic_muted()
        if cam:
            self.cam = unique(camera_users(self.wins()))
        if share:
            self.share = unique(share_users(self.wins()))
            if not self.share and self.casting and not recording_myself():   # not through the portal
                self.share = ["an app"]

    def state(self):
        """One pill: a glyph per device in use; its class (= colour) is the most sensitive one."""
        if not (self.cam or self.share or self.mic):
            return {"text": "", "class": "idle"}
        glyphs, tip = [], []
        if self.cam:
            glyphs.append(CAM)
            tip.append("Camera: " + ", ".join(self.cam))
        if self.share:
            glyphs.append(SHARE)
            tip.append("Sharing the screen: " + ", ".join(self.share))
        if self.mic:
            glyphs.append(MIC_OFF if self.muted else MIC)
            tip.append(("Microphone (muted): " if self.muted else "Microphone: ") + ", ".join(self.mic))
        tip.append("Click: mute / unmute the mic")
        cls = "cam" if self.cam else "share" if self.share else "muted" if self.muted else "mic"
        return {"text": GAP.join(ICON.format(g) for g in glyphs),
                "tooltip": html.escape("\n".join(tip), quote=False), "class": cls}


# ---- inotify on /dev/video* (and /dev, for a camera plugged in later) ----
IN_OPEN, IN_CLOSE_WRITE, IN_CLOSE_NOWRITE, IN_CREATE = 0x20, 0x08, 0x10, 0x100
libc = ctypes.CDLL(None, use_errno=True)


def watch_cameras():
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    if fd < 0:
        return -1
    libc.inotify_add_watch(fd, b"/dev", IN_CREATE)
    for dev in glob.glob("/dev/video*"):
        libc.inotify_add_watch(fd, dev.encode(), IN_OPEN | IN_CLOSE_WRITE | IN_CLOSE_NOWRITE)
    return fd


def drain(fd):
    """Read pending inotify events; True if a new video device appeared (watch it too)."""
    new = False
    try:
        buf = os.read(fd, 65536)
    except BlockingIOError:
        return False
    i = 0
    while i + 16 <= len(buf):
        _wd, mask, _cookie, n = struct.unpack_from("iIII", buf, i)
        name = buf[i + 16:i + 16 + n].rstrip(b"\0")
        if mask & IN_CREATE and name.startswith(b"video"):
            libc.inotify_add_watch(fd, b"/dev/" + name, IN_OPEN | IN_CLOSE_WRITE | IN_CLOSE_NOWRITE)
            new = True
        i += 16 + n
    return new


def hypr_events():
    """Hyprland's event socket (for `screencast`), or None outside Hyprland."""
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hypr",
                        os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""), ".socket2.sock")
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(path)
        return s
    except OSError:
        return None


def pactl_subscribe():
    return subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE)


def lines(fd, buf):
    """Read what's waiting on a raw fd: (complete lines, the unfinished rest), or (None, b"") at EOF."""
    data = os.read(fd, 65536)
    if not data:
        return None, b""
    *done, rest = (buf + data).split(b"\n")
    return done, rest


def main():
    sub, sub_buf = pactl_subscribe(), b""
    ino = watch_cameras()
    hypr, hypr_buf = hypr_events(), b""
    parts = Parts()
    parts.update(mic=True, cam=True, share=True)  # (already sharing when the bar restarted: the portal)
    last = None
    recheck_share = None                          # when to look at the screen share again, if at all
    while True:
        now = parts.state()
        if now != last:
            try:
                print(json.dumps(now), flush=True)
            except BrokenPipeError:
                break
            last = now
        if parts.share and not parts.casting and recheck_share is None:
            recheck_share = time.monotonic() + HOLD   # shown from the portal alone: keep an eye on it
        timeout = None if hypr else 60                # (60: try to reach Hyprland again)
        if recheck_share is not None:
            timeout = max(0.0, recheck_share - time.monotonic())
        fds = [sub.stdout.fileno()] + ([ino] if ino >= 0 else []) + ([hypr.fileno()] if hypr else [])
        try:
            ready, _, _ = select.select(fds, [], [], timeout)
        except InterruptedError:
            continue
        mic = cam = share = False
        if sub.stdout.fileno() in ready:
            got, sub_buf = lines(sub.stdout.fileno(), sub_buf)
            if got is None:                             # pactl died (PipeWire restarted): start again
                sub.wait()
                time.sleep(1)
                sub, sub_buf = pactl_subscribe(), b""
                mic = True
            else:                                       # recording streams, mics, default mic. Not
                mic = any(b" on source" in l or b" on server" in l for l in got)   # "client": that's us
        if ino >= 0 and ino in ready:
            drain(ino)
            cam = True
        if hypr and hypr.fileno() in ready:
            got, hypr_buf = lines(hypr.fileno(), hypr_buf)
            if got is None:                             # Hyprland went away; try again in a minute
                hypr.close()
                hypr, hypr_buf = None, b""
            else:
                for l in got:
                    if l.startswith(b"screencast>>"):
                        parts.casting = l[12:].startswith(b"1")
                        if parts.casting:               # started: show it now
                            share, recheck_share = True, None
                        elif parts.share:               # stopped: believe it once it lasts HOLD s
                            recheck_share = time.monotonic() + HOLD
        elif hypr is None and not ready:
            hypr = hypr_events()
        if recheck_share is not None and time.monotonic() >= recheck_share:
            share, recheck_share = True, None
        if mic or cam:
            time.sleep(0.25)                            # let a burst of events settle, then look once
            more, _, _ = select.select([sub.stdout.fileno()] + ([ino] if ino >= 0 else []), [], [], 0)
            if sub.stdout.fileno() in more:
                got, sub_buf = lines(sub.stdout.fileno(), sub_buf)
                if got:
                    mic = mic or any(b" on source" in l or b" on server" in l for l in got)
            if ino >= 0 and ino in more:
                drain(ino)
                cam = True
        if mic or cam or share:
            parts.update(mic=mic, cam=cam, share=share)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
