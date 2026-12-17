"""The wallpaper list, favourites/state file, applying a wallpaper and the auto-rotate timer.

No GTK in here, so `--random` (run by wallpaper-rotate.timer) stays cheap.
"""
import json
import os
import random
import subprocess

HOME = os.path.expanduser("~")
WALLS = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../wallpapers"))   # the repo's wallpapers/
CURRENT = os.path.join(HOME, ".cache", "wallpaper", "current_path.txt")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME", f"{HOME}/.cache"), "wallpaper-picker")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", f"{HOME}/.local/state"), "wallpaper-picker.json")
EXTS = (".jpg", ".jpeg", ".png", ".webp")
ROTATE = [("off", "Off"), ("30min", "Every 30 min"), ("1h", "Every hour"), ("3h", "Every 3 hours"), ("24h", "Daily")]
TIMER_DROPIN = os.path.join(HOME, ".config", "systemd", "user", "wallpaper-rotate.timer.d", "interval.conf")


def load_state():
    st = {"favorites": [], "rotate": "off"}
    try:
        with open(STATE) as f:
            st.update(json.load(f))
    except (OSError, ValueError):
        pass
    return st


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(st, f, indent=1)


def wallpapers():
    try:
        names = [n for n in os.listdir(WALLS) if n.lower().endswith(EXTS)]
    except OSError:
        names = []
    return sorted(names, key=str.lower)


def current_path():
    try:
        return open(CURRENT).read().strip()
    except OSError:
        return ""


def pretty(name):
    return os.path.splitext(name)[0].replace("-", " ").replace("_", " ").strip().capitalize()


def apply_wallpaper(path):
    """Full apply: wallpaper + pywal colours + border tint + btop + bar/notification reload.

    walset is started *by Hyprland*, not by us: this script runs inside a systemd service
    (the resident picker, or the one-shot rotate timer), and anything it starts directly -
    including swaybg, the wallpaper itself - is killed when that service stops or restarts.
    """
    import shlex
    cmd = "walset " + shlex.quote(path)
    lua = "hl.dsp.exec_cmd(" + json.dumps(cmd, ensure_ascii=False) + ")"
    if subprocess.run(["hyprctl", "dispatch", lua], capture_output=True, text=True).stdout.strip() != "ok":
        subprocess.Popen(["walset", path], start_new_session=True,      # not under Hyprland: run directly
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def random_apply():
    st, names = load_state(), wallpapers()
    favs = [n for n in st["favorites"] if n in names]
    pool = favs if len(favs) >= 2 else names
    cur = os.path.basename(current_path())
    pool = [n for n in pool if n != cur] or pool
    if pool:
        apply_wallpaper(os.path.join(WALLS, random.choice(pool)))


def set_rotate(key):
    """Point wallpaper-rotate.timer at `key` (an interval from ROTATE), or switch it off."""
    if key == "off":
        subprocess.run(["systemctl", "--user", "disable", "--now", "wallpaper-rotate.timer"], capture_output=True)
        return
    os.makedirs(os.path.dirname(TIMER_DROPIN), exist_ok=True)
    with open(TIMER_DROPIN, "w") as f:
        f.write(f"# written by wallpaper-picker.py\n[Timer]\nOnActiveSec=\nOnActiveSec={key}\n"
                f"OnUnitActiveSec=\nOnUnitActiveSec={key}\n")
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    subprocess.run(["systemctl", "--user", "enable", "wallpaper-rotate.timer"], capture_output=True)
    subprocess.run(["systemctl", "--user", "restart", "wallpaper-rotate.timer"], capture_output=True)
