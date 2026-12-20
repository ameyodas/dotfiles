#!/usr/bin/env python3
"""What Super+; lists and does, without the window (window.py is the card; __main__.py runs it).

Four groups:
  Snippets     saved texts: ~/.config/hypr/snippets.toml (key, optional desc, optional icon, text with
               {placeholders}), and personal ones (email, phone...) in snippets.local.toml beside it,
               which git ignores so they never reach the public repo. A private key hides a shared one.
  Shorthands   the fish abbreviations (~/.config/fish/conf.d/abbr.fish: one list for both), typed as the
               full command into any window: SSH sessions, containers, web consoles, database shells
  Generators   IDs, secrets, timestamps, a free port, a command's output...; secrets are pasted as
               sensitive, so clipboard history skips them
  Transforms   the clipboard (or the selected text) reshaped: case, lines, encodings, JSON, JWT, time,
               hashes, clean links... (transforms.py)
Recently used ones come first (~/.local/state/snippets/recent.json).
"""
import datetime
import json
import os
import re
import subprocess
import time
import base64
import secrets
import shlex
import socket
import string
import tomllib
import uuid

import transforms
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

FILE = os.path.expanduser("~/.config/hypr/snippets.toml")
ABBR = os.path.expanduser("~/.config/fish/conf.d/abbr.fish")       # the shorthands, shared with fish
LOCAL = os.path.expanduser("~/.config/hypr/snippets.local.toml")   # private, gitignored
LOCAL_TEMPLATE = """# Private snippets: same format as snippets.toml, but git ignores this file, so personal
# details (email, phone, address...) stay on this machine. Shown with a lock in the Super+; card.

[[snippet]]
key = "email"
text = "you@example.com"
"""
RECENT = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                      "snippets", "recent.json")

LOCK = ""
# icon for a snippet without its own `icon`: by the placeholder it uses, else by what it types
ICON_BY_PLACEHOLDER = [
    (("date", "now", "iso", "weekday"), ""),   # calendar
    (("time",), ""),                           # clock
    (("uuid",), "𐂖"),                           # tag
    (("branch",), ""),                         # git branch
    (("cwd",), ""),                            # folder
    (("clip",), ""),                           # clipboard
]
ICON_EMAIL, ICON_PHONE, ICON_TEXT = "", "", ""

GROUPS = ["All", "Snippets", "Shorthands", "Generators", "Transforms"]
CURSOR = "\x02"        # where {cursor} (or a shorthand's %) puts the cursor after typing
ICON_SHORTHAND = ""                      # terminal
ULID_ABC = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # Crockford base32


def load_shorthands():
    """The fish abbreviations: the `abbr -a KEY [--set-cursor] EXPANSION` lines of abbr.fish."""
    try:
        lines = open(ABBR).read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        m = re.match(r"\s*abbr\s+-a\s+(\S+)\s+(--set-cursor\s+)?(.+?)\s*$", line)
        if not m:
            continue
        key, cur, rest = m.groups()
        try:
            text = " ".join(shlex.split(rest))
        except ValueError:
            continue
        if cur:
            text = text.replace("%", CURSOR, 1)
        out.append({"key": key, "text": text, "group": "Shorthands", "raw": True, "private": False,
                    "icon": ICON_SHORTHAND, "file": ABBR})
    return out


def free_port():
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return str(so.getsockname()[1])


def ulid():
    n = (int(time.time() * 1000) << 80) | secrets.randbits(80)
    return "".join(ULID_ABC[(n >> (5 * i)) & 31] for i in reversed(range(26)))


def password(n=20):
    """Letters, digits and symbols, at least one of each."""
    sym = "!@#$%^&*-_=+?"
    pool = string.ascii_letters + string.digits + sym
    while True:
        p = "".join(secrets.choice(pool) for _ in range(n))
        if (any(c.islower() for c in p) and any(c.isupper() for c in p)
                and any(c.isdigit() for c in p) and any(c in sym for c in p)):
            return p


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
        try:
            so.connect(("10.255.255.255", 1))          # sends nothing; picks the outgoing interface
            return so.getsockname()[0]
        except OSError:
            return ""


LOREM = ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut "
         "labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco "
         "laboris nisi ut aliquip ex ea commodo consequat.")

# key, what it makes, icon (Tabler), sensitive (kept out of clipboard history), maker
GENERATORS = [
    ("uuid", "UUID v4, random", "", False, lambda: str(uuid.uuid4())),
    ("uuid7", "UUID v7, sorts by time", "", False, lambda: str(uuid.uuid7())),
    ("ulid", "ULID, sorts by time, 26 characters", "", False, ulid),
    ("nanoid", "Nano ID, 21 URL-safe characters", "", False,
     lambda: "".join(secrets.choice(string.ascii_letters + string.digits + "_-") for _ in range(21))),
    ("secret", "secret key: 32 random bytes, URL-safe base64 (NEXTAUTH_SECRET, JWT…)", "", True,
     lambda: secrets.token_urlsafe(32)),
    ("hex", "64 hex characters, 32 random bytes (API keys, webhook secrets)", "", True,
     lambda: secrets.token_hex(32)),
    ("password", "password: 20 characters, with digits and symbols", "", True, password),
    ("fernet", "Fernet key (Python cryptography)", "", True,
     lambda: base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()),
    ("ts", "Unix time, seconds", "", False, lambda: str(int(time.time()))),
    ("tsms", "Unix time, milliseconds", "", False, lambda: str(int(time.time() * 1000))),
    ("port", "a free local port", "", False, free_port),
    ("ip", "this machine's local IP address", "", False, local_ip),
    ("lorem", "a paragraph of placeholder text", "", False, lambda: LOREM),
    ("cmd", "command output: type a command; what it prints is pasted (runs in the focused terminal's folder)",
     "", False, None),
]


def load_transforms():
    return [{"key": k, "desc": d, "icon": i, "fn": f, "group": "Transforms", "text": "", "raw": True,
             "private": False} for k, d, i, f in transforms.TRANSFORMS]


def read_input(source="clipboard"):
    """A transform's input: (text, bytes). The clipboard's text if it has any, else its first kind of
    data (an image...) with text None; source "selection" reads the text selected in your app."""
    primary = ["--primary"] if source == "selection" else []
    try:
        types = subprocess.run(["wl-paste", *primary, "--list-types"], capture_output=True, text=True,
                               timeout=2).stdout.split()
        if not types:
            return None, b""
        texty = next((t for t in types if t.startswith("text/plain")), None) or \
            next((t for t in types if t in ("UTF8_STRING", "TEXT", "STRING") or t.startswith("text/")), None)
        raw = subprocess.run(["wl-paste", *primary, "-n", "--type", texty or types[0]], capture_output=True,
                             timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None, b""
    if texty:
        try:
            return raw.decode("utf-8"), raw
        except UnicodeDecodeError:
            pass
    return None, raw


def load_generators():
    return [{"key": k, "desc": d, "icon": i, "sensitive": sens, "make": f, "group": "Generators",
             "text": "", "raw": True, "private": False} for k, d, i, sens, f in GENERATORS]


def run_cmd(cmd, cwd=None):
    """Run a command in fish (in cwd, else the focused window's folder). -> (True, what it printed)
    or (False, why it failed)."""
    try:
        out = subprocess.run(["fish", "-c", cmd], capture_output=True, text=True, timeout=10,
                             cwd=cwd or focused_cwd() or os.path.expanduser("~"))
    except subprocess.TimeoutExpired:
        return False, "took longer than 10 s"
    # some commands exit non-zero after printing what you wanted (fish's `string replace` with
    # nothing to replace, grep -c with no match): their output still counts
    if out.returncode != 0 and not out.stdout.strip():
        return False, (out.stderr.strip().splitlines() or [f"exit code {out.returncode}"])[0]
    return True, out.stdout.rstrip("\n")


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def notify(msg):
    subprocess.Popen(["notify-send", "-a", "Snippets", "-i", "accessories-text-editor", msg])


def load_file(path, required, private):
    try:
        with open(path, "rb") as f:
            found = [s for s in tomllib.load(f).get("snippet", []) if s.get("key") and "text" in s]
    except FileNotFoundError:
        if required:
            notify(f"{os.path.basename(path)} is missing")
        return []
    except (OSError, tomllib.TOMLDecodeError) as e:
        notify(f"{os.path.basename(path)}: {e}")
        return []
    for s in found:
        s["private"] = private
    return found


def load():
    """Private snippets first; a private key hides a shared one of the same name."""
    private = load_file(LOCAL, False, True)
    keys = {s["key"] for s in private}
    found = private + [s for s in load_file(FILE, True, False) if s["key"] not in keys]
    for s in found:
        s["group"], s["file"] = "Snippets", LOCAL if s["private"] else FILE
    return found


def rid(s):
    """The key recent.json remembers it by (snippets keep their plain key, as before)."""
    return s["key"] if s["group"] == "Snippets" else s["group"].lower() + ":" + s["key"]


def recent():
    try:
        with open(RECENT) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def used(key):
    """Remember when this snippet was last used (for the order next time)."""
    data = recent()
    data[key] = time.time()
    try:
        os.makedirs(os.path.dirname(RECENT), exist_ok=True)
        with open(RECENT + ".tmp", "w") as f:
            json.dump(data, f)
        os.replace(RECENT + ".tmp", RECENT)
    except OSError:
        pass


def by_recent(snippets):
    """Most recently used first; never-used ones after, in file order."""
    last = recent()
    order = {id(s): i for i, s in enumerate(snippets)}
    return sorted(snippets, key=lambda s: (-last.get(rid(s), 0), order[id(s)]))


def edit(path):
    if path == LOCAL and not os.path.exists(LOCAL):
        with open(LOCAL, "w") as f:
            f.write(LOCAL_TEMPLATE)
    subprocess.Popen(["xdg-open", path], start_new_session=True)


def focused_cwd():
    """The working folder of the focused window's deepest child process (a terminal's shell)."""
    try:
        pid = json.loads(sh("hyprctl", "activewindow", "-j") or "{}").get("pid")
    except ValueError:
        return ""
    if not pid:
        return ""
    pid = str(pid)
    for _ in range(8):                       # terminal -> shell -> ... (follow the newest child)
        kids = []
        for task in os.listdir(f"/proc/{pid}/task") if os.path.isdir(f"/proc/{pid}/task") else []:
            try:
                kids += open(f"/proc/{pid}/task/{task}/children").read().split()
            except OSError:
                pass
        if not kids:
            break
        pid = max(kids, key=int)
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return ""


class Filler:
    """Fills {placeholders}; each value is worked out once, so a row shows exactly what's typed."""

    def __init__(self):
        now = datetime.datetime.now().astimezone()
        self.cache = {}
        self.make = {
            "date": lambda: now.strftime("%d/%m/%Y"),
            "time": lambda: now.strftime("%-I:%M %p"),
            "now": lambda: now.strftime("%a %-d %b %Y, %-I:%M %p"),
            "iso": lambda: now.isoformat(timespec="seconds"),
            "weekday": lambda: now.strftime("%A"),
            "clip": lambda: sh("wl-paste", "-n"),
            "uuid": lambda: str(uuid.uuid4()),
            "cwd": lambda: self.value("_cwd"),
            "branch": lambda: sh("git", "-C", self.value("_cwd") or ".", "branch", "--show-current").strip(),
            "_cwd": focused_cwd,
            "cursor": lambda: CURSOR,
        }

    def value(self, name):
        if name not in self.cache:
            f = self.make.get(name)
            self.cache[name] = f() if f else "{" + name + "}"
        return self.cache[name]

    def __call__(self, text):
        text = text.replace("{{", "\0").replace("}}", "\1")
        text = re.sub(r"\{(\w+)\}", lambda m: self.value(m.group(1)), text)
        return text.replace("\0", "{").replace("\1", "}")


def placeholders(text):
    return set(re.findall(r"(?<!\{)\{(\w+)\}", text))


def icon(s, filled):
    if s.get("icon"):
        return s["icon"]
    names = placeholders(s["text"])
    for keys, glyph in ICON_BY_PLACEHOLDER:
        if names & set(keys):
            return glyph
    one = filled.strip()
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", one):
        return ICON_EMAIL
    if re.fullmatch(r"\+?[\d\s().-]{7,}", one) and sum(c.isdigit() for c in one) >= 7:
        return ICON_PHONE
    return ICON_TEXT


def type_text(text, sensitive=False, addr="", wait=True):
    """Pasted, not typed (desk/actions/paste.sh): typed keys reach Windsurf / VS Code as the wrong
    keys and Chromium apps drop typed emoji. The clipboard gets back what it had. A cursor mark
    becomes Left presses after the paste; sensitive text stays out of clipboard history."""
    before, mark, after = text.partition(CURSOR)
    after = after.replace(CURSOR, "")
    env = dict(os.environ, PASTE_LEFT=str(len(after)) if mark else "0")
    if sensitive:
        env["PASTE_SENSITIVE"] = "1"
    p = subprocess.Popen([DESK, "paste", "text", *([addr] if addr else [])], stdin=subprocess.PIPE,
                         env=env, start_new_session=True)
    p.stdin.write((before + after).encode())
    p.stdin.close()
    if wait:
        p.wait()


def copy_text(text, sensitive=False):
    subprocess.run(["wl-copy", *(["--sensitive"] if sensitive else []), "--", text.replace(CURSOR, "")])


def preview(text):
    one = text.replace(CURSOR, "").strip().replace("\n", " ⏎ ")
    return one if len(one) <= 60 else one[:59] + "…"


def make(s):
    """A generator's value (None for cmd, which needs a command first)."""
    return s["make"]() if s.get("make") else None


def by_key(key):
    """desk snippets KEY: snippets first, then shorthands, generators, transforms (on the clipboard)."""
    fill = Filler()
    for s in load() + load_shorthands() + load_generators() + load_transforms():
        if s["key"] == key:
            if s["group"] == "Transforms":
                ok, out = transforms.apply(s["fn"], *read_input())
                if not ok:
                    notify(f"{key}: {out}")
                return s, out if ok else None
            return s, (make(s) if s["group"] == "Generators" else s["text"] if s.get("raw") else fill(s["text"]))
    return None, None
