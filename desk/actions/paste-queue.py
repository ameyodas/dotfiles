#!/usr/bin/env python3
"""Paste queue: line up several things, then paste them one after another, in order.

Super+Shift+V starts collecting: everything you copy joins the queue (the bar shows how many).
Then each Ctrl+V (Ctrl+Shift+V in terminals) pastes the next one. Collecting stops at the first
paste, so copying afterwards is normal again. When the last one is pasted, or you cancel
(Super+Shift+V again, or click the bar item), Ctrl+V is normal again and the clipboard holds
what it had before you started. A queue left alone for 10 minutes clears itself.

The clipboard manager (Super+V) can fill it too: mark entries (Ctrl+Space or Ctrl+click) and
press Enter, or "Queue lines" to paste a multi-line entry one line at a time.

While a queue is waiting, Hyprland binds Ctrl+V and Ctrl+Shift+V to `desk paste-queue next`
(bound and removed live with hyprctl eval; nothing in the config changes). The items live in
$XDG_RUNTIME_DIR/paste-queue (memory only, private to you, gone at logout) and are pasted with
wl-copy --sensitive, so they don't fill the clipboard history with duplicates.

  desk paste-queue              start collecting, or cancel a queue (Super+Shift+V)
  desk paste-queue next         paste the next item (Ctrl+V while a queue is waiting)
  desk paste-queue cancel       clear the queue (the bar item's click)
  desk paste-queue load         queue items given as JSON on stdin: [{"type": ..., "data": base64}]
  desk paste-queue lines        queue each non-empty line of the text on stdin
  desk paste-queue waybar       the bar item (JSON; refreshed with SIGRTMIN+12)
  desk paste-queue add | keep   internal: one copy from wl-paste --watch | the background keeper
"""
import base64
import contextlib
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from desklib import DESK, RUNTIME  # noqa: E402

DIR = os.path.join(RUNTIME, "paste-queue")
STATE = os.path.join(DIR, "state.json")
ORIG = os.path.join(DIR, "orig")           # the clipboard from before the queue started
IDLE = 10 * 60                             # an untouched queue clears itself after this long (s)
SETTLE = 0.4                               # wl-paste --watch reports the current clipboard at once: skip it
SIGNAL = 12                                # waybar custom/pastequeue
MAX_ITEM = 50 * 1024 * 1024
ICON = "\uea6d"                            # Tabler clipboard-list

BIND = """for _, b in ipairs(PASTE_QUEUE_BINDS or {}) do b:remove() end
PASTE_QUEUE_BINDS = {
  hl.bind("CTRL + V", hl.dsp.exec_cmd("%(cmd)s"), { description = "Paste the next queued item" }),
  hl.bind("CTRL + SHIFT + V", hl.dsp.exec_cmd("%(cmd)s"), { description = "Paste the next queued item" }),
}"""
UNBIND = "for _, b in ipairs(PASTE_QUEUE_BINDS or {}) do b:remove() end PASTE_QUEUE_BINDS = nil"


# ── state ──
@contextlib.contextmanager
def locked():
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    with open(os.path.join(DIR, "lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(st):
    st["touched"] = time.time()
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)
    bar()


def bar():
    subprocess.run(["pkill", f"-RTMIN+{SIGNAL}", "-x", "waybar"], stderr=subprocess.DEVNULL)


def hypr_eval(code):
    subprocess.run(["hyprctl", "eval", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def clipboard():
    """(mime type, bytes) of the clipboard now: text if it has any, else an image; None if neither."""
    types = subprocess.run(["wl-paste", "--list-types"], capture_output=True, text=True).stdout.split("\n")
    pick = next((t for t in ("text/plain;charset=utf-8", "text/plain", "UTF8_STRING") if t in types), None)
    pick = pick or next((t for t in types if t.startswith("image/")), None)
    if not pick:
        return None
    data = subprocess.run(["wl-paste", "--no-newline", "--type", pick], capture_output=True).stdout
    if not data or len(data) > MAX_ITEM:
        return None
    return ("text/plain;charset=utf-8" if not pick.startswith("image/") else pick), data


def put(st, mime, data, sensitive=False):
    """Add one item to the queue (state is saved by the caller)."""
    name = f"{st['seq']:04d}"
    st["seq"] += 1
    with open(os.path.join(DIR, name), "wb") as f:
        f.write(data)
    if mime.startswith("image/"):
        label = "Image"
    elif sensitive:
        label = "••••••"
    else:
        label = " ".join(data.decode(errors="replace").split())[:60] or "(spaces)"
    st["items"].append({"file": name, "type": mime, "label": label})


def begin(mode):
    """A new queue: remember the clipboard, take over Ctrl+V, start the keeper."""
    shutil.rmtree(DIR, ignore_errors=True)
    os.makedirs(DIR, mode=0o700)
    st = {"mode": mode, "items": [], "seq": 0, "started": time.time()}
    now = clipboard()
    if now:
        with open(ORIG, "wb") as f:
            f.write(now[1])
        st["orig_type"] = now[0]
    hypr_eval(BIND % {"cmd": f"{DESK} paste-queue next"})
    subprocess.Popen([DESK, "paste-queue", "keep"], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return st


def finish(delay=0.0):
    """Ctrl+V back to normal, the old clipboard back, the queue gone."""
    hypr_eval(UNBIND)
    st = load() or {}
    if delay:
        time.sleep(delay)                  # the app reads the last item after the key press, not on it
    if st.get("orig_type") and os.path.exists(ORIG):
        with open(ORIG, "rb") as f:
            subprocess.run(["wl-copy", "--type", st["orig_type"]], stdin=f)
    shutil.rmtree(DIR, ignore_errors=True)
    bar()


# ── commands ──
def toggle():
    with locked():
        if load():
            finish()
            return
        save(begin("collect"))


def add():
    """One copy while collecting (from wl-paste --watch: the data is on stdin, read again by type)."""
    sys.stdin.buffer.read()
    with locked():
        st = load()
        if not st or st["mode"] != "collect" or time.time() - st.get("watching", 0) < SETTLE:
            return
        got = clipboard()
        if not got:
            return
        last = st["items"][-1] if st["items"] else None
        if last:                                   # some apps announce one copy twice
            with open(os.path.join(DIR, last["file"]), "rb") as f:
                if f.read() == got[1]:
                    return
        put(st, *got, sensitive=os.environ.get("CLIPBOARD_STATE") == "sensitive")
        save(st)


def next_item():
    with locked():
        st = load()
        if not st:
            hypr_eval(UNBIND)                      # a stray bind (shouldn't happen): normal paste
            subprocess.run([DESK, "paste", "key"])
            return
        if st["mode"] == "collect":
            st["mode"] = "paste"                   # the keeper stops collecting
            if not st["items"]:                    # nothing copied yet: a normal paste, queue ends
                save(st)
                finish()
                subprocess.run([DESK, "paste", "key"])
                return
        if not st["items"]:                        # the last one is still landing: a normal paste
            subprocess.run([DESK, "paste", "key"])
            return
        item = st["items"].pop(0)
        path = os.path.join(DIR, item["file"])
        env = dict(os.environ, PASTE_KEEP="1", PASTE_SENSITIVE="1", PASTE_TYPE=item["type"])
        with open(path, "rb") as f:
            subprocess.run([DESK, "paste", "text"], stdin=f, env=env)
        os.remove(path)
        save(st)
        if st["items"]:
            time.sleep(0.15)                       # a quick second Ctrl+V waits for this paste to land
            return
    finish(delay=0.6)


def cancel():
    with locked():
        if load():
            finish()


def load_items(lines=False):
    raw = sys.stdin.buffer.read()
    if lines:
        new = [("text/plain;charset=utf-8", ln.strip().encode())
               for ln in raw.decode(errors="replace").splitlines() if ln.strip()]
    else:
        new = [(it["type"], base64.b64decode(it["data"])) for it in json.loads(raw or "[]")]
    if not new:
        return
    with locked():
        st = load() or begin("paste")
        st["mode"] = "paste"                       # handed over: no collecting
        for mime, data in new:
            put(st, mime, data)
        save(st)


def keep():
    """Runs while a queue exists: collects copies (in collect mode), clears an idle queue."""
    watcher = None
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while True:
            st = load()
            if not st:
                return
            if st["mode"] == "collect" and watcher is None:
                with locked():
                    st = load()
                    if st:
                        st["watching"] = time.time()
                        save(st)
                watcher = subprocess.Popen(["wl-paste", "--watch", DESK, "paste-queue", "add"],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif st["mode"] != "collect" and watcher is not None:
                watcher.terminate()
                watcher = None
            if time.time() - st.get("touched", 0) > IDLE:
                with locked():
                    if load():
                        finish()
                return
            time.sleep(0.5)
    finally:
        if watcher is not None:
            watcher.terminate()


def waybar():
    st = load()
    if not st:
        print(json.dumps({"text": "", "class": "empty"}))
        return
    n = len(st["items"])
    text = f'<span font_family="tabler-icons" size="120%" rise="-1298">{ICON}</span> {n}'
    if st["mode"] == "collect":
        head = "Paste queue: copy things, then Ctrl+V pastes them in order"
    else:
        head = f"Paste queue: Ctrl+V pastes the next of {n}"
    rows = [f"{i}. {it['label']}" for i, it in enumerate(st["items"][:12], 1)]
    if n > 12:
        rows.append(f"… and {n - 12} more")
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    tip = "\n".join([head, *map(esc, rows), "(click to cancel)"])
    print(json.dumps({"text": text, "class": "queue", "tooltip": tip}))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    {"toggle": toggle, "add": add, "next": next_item, "cancel": cancel, "keep": keep, "waybar": waybar,
     "load": load_items, "lines": lambda: load_items(lines=True)}.get(cmd, toggle)()
