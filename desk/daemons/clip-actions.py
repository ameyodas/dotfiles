#!/usr/bin/env python3
"""Clipboard that knows what you copied.

Copy something it recognises and a small notification offers what fits:
  link            Open · Send to phone · QR code
  colour          swatch, Copy as RGB · Copy as HSL (or as hex)
  file / folder   Open · Show in folder · Edit
  git commit      Show it (looks in the dotfiles repo and the git repos under ~/dev)
  error message   Explain · Fix (Ask Claude)
  email address   Write an email
Anything else copied stays silent, and so does text copied again within 30 minutes or replaced
within a moment (dictation pasting through the clipboard and putting your old clipboard back).
Super+Shift+V opens every action for the clipboard as a menu
(Ask Claude, translate, send to phone, QR code, search the web, ...), whatever it is.

Passwords stay private: copies marked by a password manager are ignored, and so is the text
this script or Ask Claude copied themselves.
  desk clip-actions            (clip-actions.service: wl-paste --watch hands it each copy)
  desk clip-actions --menu     the Super+Shift+V menu
"""
import colorsys
import hashlib
import html
import json
import os
import re
import shlex
import struct
import subprocess
import sys
import time
import zlib

HOME = os.path.expanduser("~")
CACHE = f"{HOME}/.cache/clip-actions"
SKIP = f"{CACHE}/skip"            # sha1 of text to ignore once (our own copies)
RECENT = f"{CACHE}/recent.json"   # {sha1: time} of everything copied lately
QUIET_FOR = 30 * 60               # text copied again within this long stays silent
SETTLE = 0.8                      # a copy replaced within this long (s) was only passing through
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name
THEME = f"{HOME}/.config/rofi/theme.rasi"

URL = re.compile(r"^(https?://|www\.)\S+$", re.I)
HEX = re.compile(r"^#?([0-9a-f]{6}|[0-9a-f]{3})$", re.I)
RGB = re.compile(r"^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*[\d.]+\s*)?\)$", re.I)
SHA = re.compile(r"^[0-9a-f]{7,40}$")
EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
ERROR = re.compile(r"Traceback \(most recent call last\)|\b\w*(Error|Exception)\b[:(]|^error(\[\w+\])?:|"
                   r"panicked at|\bfatal:|Segmentation fault|command not found|No such file or directory|"
                   r"\bFAILED\b|undefined reference|cannot find|permission denied", re.I | re.M)


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw).stdout.strip()


def detach(cmd):
    subprocess.Popen(cmd if isinstance(cmd, list) else ["sh", "-c", cmd], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


def copy(text):
    """Copy without suggesting actions for our own copy."""
    os.makedirs(CACHE, exist_ok=True)
    open(SKIP, "w").write(sha(text))
    subprocess.run(["wl-copy"], input=text.encode())


# ── what is it ───────────────────────────────────────────────────────────────────────────
def colour(t):
    m = HEX.match(t)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)), "hex"
    m = RGB.match(t)
    if m and all(int(v) <= 255 for v in m.groups()):
        return tuple(int(v) for v in m.groups()), "rgb"
    return None, None


def as_path(t):
    if "\n" in t or len(t) > 1024:
        return None
    p = os.path.expanduser(t.strip().strip("'\"").removeprefix("file://"))
    return p if p.startswith("/") and os.path.exists(p) else None


def repos():
    """Git repos to look for commits in (cached for an hour)."""
    f = f"{CACHE}/repos.json"
    try:
        if time.time() - os.path.getmtime(f) < 3600:
            return json.load(open(f))
    except (OSError, ValueError):
        pass
    dots = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../.."))   # this repo
    found = [dots] if os.path.isdir(f"{dots}/.git") else []
    for root, dirs, _ in os.walk(f"{HOME}/dev"):
        if ".git" in dirs:
            found.append(root)
            dirs[:] = []
        elif root.count("/") - HOME.count("/") >= 4:
            dirs[:] = []
        else:
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "target", "venv")]
    os.makedirs(CACHE, exist_ok=True)
    json.dump(found, open(f, "w"))
    return found


def commit_repo(t):
    if not (SHA.match(t) and re.search(r"\d", t) and re.search(r"[a-f]", t)):
        return None
    for r in repos():
        if subprocess.run(["git", "-C", r, "cat-file", "-e", f"{t}^{{commit}}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            return r
    return None


def classify(t, deep=True):
    """(kind, title, icon, [(action id, label)]) or None. deep=False skips the git-repo search
    (a quick look for list icons: a commit hash then counts as plain text)."""
    s = t.strip()
    if URL.match(s):
        return "url", s, "applications-internet", [("open", "Open"), ("phone", "Send to phone"), ("qr", "QR code")]
    rgb, form = colour(s)
    if rgb:
        acts = [("rgb", "Copy as RGB"), ("hsl", "Copy as HSL")]
        if form == "rgb":
            acts = [("hex", "Copy as hex"), ("hsl", "Copy as HSL")]
        return "colour", s, swatch(rgb), acts
    p = as_path(s)
    if p:
        acts = [("open", "Open"), ("folder", "Show in folder")]
        if os.path.isfile(p) and os.path.getsize(p) < 5_000_000:
            acts.append(("edit", "Edit"))
        return "path", p.replace(HOME, "~", 1), "folder" if os.path.isdir(p) else "text-x-generic", acts
    if EMAIL.match(s):
        return "email", s, "mail-message-new", [("mail", "Write an email")]
    r = commit_repo(s) if deep else None
    if r:
        subj = sh(["git", "-C", r, "log", "-1", "--format=%s", s])
        return "commit", f"{os.path.basename(r)}: {subj}", "git", [("show", "Show commit")]
    if ERROR.search(s) and len(s) < 8000:
        # the last error line says what went wrong (a Python traceback starts with its header)
        lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
        hits = [ln for ln in lines if ERROR.search(ln) and not ln.startswith("Traceback")]
        return "error", (hits[-1] if hits else lines[0])[:120], "dialog-error", [("explain", "Explain"), ("fix", "Fix")]
    return None


def swatch(rgb):
    """A 48px PNG of the colour, for the notification icon."""
    os.makedirs(CACHE, exist_ok=True)
    path = f"{CACHE}/swatch-{'%02x%02x%02x' % rgb}.png"
    if not os.path.exists(path):
        n = 48
        raw = b"".join(b"\x00" + bytes(rgb) * n for _ in range(n))

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        open(path, "wb").write(png)
    return path


# ── doing it ─────────────────────────────────────────────────────────────────────────────
def act(action, text, kind):
    s = text.strip()
    if action == "open":
        p = as_path(s)
        detach(["xdg-open", p or (s if "://" in s else "https://" + s)])
    elif action == "folder":
        detach(["dolphin", "--select", as_path(s)])
    elif action == "edit":
        detach(["kitty", "nvim", as_path(s)])
    elif action == "phone":
        detach(["sh", "-c", 'id=$(kdeconnect-cli -a --id-only | head -1); [ -n "$id" ] && '
                f'kdeconnect-cli -d "$id" --share-text {shlex.quote(s)} && notify-send -a Clipboard -i smartphone -u low -t 2500 '
                '"Sent to your phone" || notify-send -a Clipboard -i dialog-warning "Phone not reachable"'])
    elif action == "qr":
        out = f"{CACHE}/qr.png"
        subprocess.run(["qrencode", "-s", "12", "-m", "2", "-o", out, s])
        detach(["xdg-open", out])
    elif action in ("rgb", "hsl", "hex"):
        rgb, _ = colour(s)
        if action == "rgb":
            copy("rgb(%d, %d, %d)" % rgb)
        elif action == "hex":
            copy("#%02x%02x%02x" % rgb)
        else:
            h, l, sat = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
            copy(f"hsl({round(h * 360)}, {round(sat * 100)}%, {round(l * 100)}%)")
    elif action == "mail":
        detach(["xdg-open", "mailto:" + s])
    elif action == "show":
        r = commit_repo(s)
        if r:
            detach(["kitty", "--directory", r, "sh", "-c", f"git show --stat --patch {shlex.quote(s)}"])
    elif action in ("explain", "fix", "translate", "shorten", "reply", "ask"):
        ask(text, None if action == "ask" else action)
    elif action == "web":
        detach(["xdg-open", "https://www.google.com/search?q=" + __import__("urllib.parse").parse.quote(s[:500])])


def ask(text, action=None):
    """Ask Claude about this text (hands it over in a file Ask Claude deletes after reading)."""
    import tempfile
    os.makedirs(CACHE, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="ask-", suffix=".txt", dir=CACHE)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    detach([DESK, "ask-claude", "--file", path] + (["--do", action] if action else []))


def suggest(text):
    c = classify(text)
    if not c:
        return
    kind, title, icon, acts = c
    label = {"url": "Link copied", "colour": "Colour copied", "path": "Path copied", "email": "Email address copied",
             "commit": "Commit copied", "error": "Error copied"}[kind]
    cmd = ["notify-send", "-a", "Clipboard", "-u", "low", "-t", "6000", "-i", icon,
           "-h", "string:x-canonical-private-synchronous:clip-actions", "--wait"]
    for a, lbl in acts:
        cmd += ["-A", f"{a}={lbl}"]
    cmd += [label, title]
    if os.fork() == 0:                                     # wait for a click without holding wl-paste up
        os.setsid()
        # Dictation (Hex) and some apps paste through the clipboard: they copy their text, paste
        # it, and put the old clipboard back a moment later. Only speak up for a copy that stays.
        time.sleep(SETTLE)
        now = subprocess.run(["wl-paste", "--no-newline"], capture_output=True, text=True).stdout
        if now.strip() != text.strip():
            os._exit(0)
        chosen = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
        if chosen:
            act(chosen, text, kind)
        os._exit(0)


def watch():
    """One copy, from wl-paste --watch (the text is on stdin)."""
    types = sh(["wl-paste", "--list-types"])
    if re.search(r"passwordManagerHint|x-kde-passwordManager|secret", types, re.I):
        return
    text = sys.stdin.buffer.read(20001).decode(errors="replace")
    if not text.strip() or len(text) > 20000:
        return
    h = sha(text)
    try:
        if open(SKIP).read().strip() == h:
            os.remove(SKIP)
            return
    except OSError:
        pass
    # Copied lately already: say nothing. This is also the old clipboard coming back after
    # Hex pastes a dictation (it copies the transcript, pastes, then restores what you had).
    now = time.time()
    try:
        recent = {k: t for k, t in json.load(open(RECENT)).items() if now - t < QUIET_FOR}
    except (OSError, ValueError):
        recent = {}
    seen = h in recent
    recent[h] = now
    os.makedirs(CACHE, exist_ok=True)
    tmp = RECENT + ".tmp"
    json.dump(dict(sorted(recent.items(), key=lambda kv: kv[1])[-200:]), open(tmp, "w"))
    os.replace(tmp, RECENT)
    if not seen:
        suggest(text)


def menu():
    if subprocess.run(["pidof", "-q", "rofi"]).returncode == 0:   # Super+Shift+V again: close the open menu
        subprocess.run(["pkill", "-x", "rofi"])
        return
    text = sh(["wl-paste", "--no-newline"])
    if not text:
        detach(["notify-send", "-a", "Clipboard", "-i", "edit-paste", "-u", "low", "-t", "2500", "The clipboard is empty"])
        return
    c = classify(text)
    rows = list(c[3]) if c else []
    rows += [("explain", "Ask Claude: explain"), ("fix", "Ask Claude: fix"), ("translate", "Ask Claude: translate"),
             ("shorten", "Ask Claude: shorten"), ("reply", "Ask Claude: draft a reply"), ("ask", "Ask Claude…"),
             ("phone", "Send to phone"), ("qr", "QR code"), ("web", "Search the web")]
    seen, uniq = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            uniq.append(r)
    preview = text.strip().replace("\n", " ⏎ ")
    preview = preview[:90] + ("…" if len(preview) > 90 else "")
    pick = subprocess.run(
        ["rofi", "-dmenu", "-i", "-no-custom", "-format", "i", "-p", "", "-matching", "fuzzy", "-mesg", html.escape(preview),
         "-theme", THEME, "-theme-str",
         # the preview line above the box (the theme's mainbox has no message slot of its own)
         'entry { placeholder: "What to do with it…"; } listview { lines: 9; }'
         ' mainbox { children: [ message, inputbar, listview ]; }'],
        input="\n".join(lbl for _, lbl in uniq), capture_output=True, text=True).stdout.strip()
    if pick.isdigit():
        act(uniq[int(pick)][0], text, c[0] if c else "")


if __name__ == "__main__":
    if "--menu" in sys.argv:
        menu()
    else:
        watch()
