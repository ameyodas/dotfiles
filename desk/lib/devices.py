"""Who is using the microphone, the camera or the screen: app names from PipeWire, /dev/video*
and Hyprland's windows. Used by the bar's privacy pill (bar/privacy.py) and by mic-awake."""
import json
import os
import subprocess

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
