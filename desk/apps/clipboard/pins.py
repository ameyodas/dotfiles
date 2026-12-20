"""Pinned entries: kept apart from cliphist, so Clear all, cliphist's 750-entry limit and reboots
never touch them. One file per entry in ~/.local/share/clipboard-pins/, plus pins.json for their
order (newest pin first) and what each one is. (Not under ~/.local/share/desk: that's a link
into the dotfiles repo, and pins are private.)

Pinning moves an entry out of the history (no duplicate row); unpinning puts it back at the top of
the history, so nothing is lost either way. Pasting a pin copies it, which makes cliphist store it
again: hides_from_history() keeps that copy out of the list while the pin exists.
"""
import hashlib
import json
import os

DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "clipboard-pins")
INDEX = os.path.join(DIR, "pins.json")
PREFIX = "pin:"   # pinned items' ids, so they never clash with cliphist's numbers


def _load():
    try:
        with open(INDEX) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save(entries):
    os.makedirs(DIR, exist_ok=True)
    tmp = INDEX + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entries, f, indent=1)
    os.replace(tmp, INDEX)


def _file(e):
    return os.path.join(DIR, f"{e['key']}.{e.get('ext') or 'txt'}")


def label_of(text):
    """The one-line form the list shows (and cliphist's own preview uses)."""
    return " ".join(text.split())


def items():
    """Pinned entries as list items (same shape as history.history()), in pin order."""
    out = []
    for e in _load():
        path = _file(e)
        if not os.path.exists(path):
            continue
        it = {"id": PREFIX + e["key"], "kind": e["kind"], "pinned": True, "file": path}
        if e["kind"] == "image":
            it.update(preview="", ext=e["ext"], dims=e["dims"], size=e["size"])
        else:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            it.update(preview=text[:500], label=label_of(text)[:300], full=label_of(text))
        out.append(it)
    return out


def is_pin(cid):
    return cid.startswith(PREFIX)


def read(cid):
    key = cid[len(PREFIX):]
    for e in _load():
        if e["key"] == key:
            with open(_file(e), "rb") as f:
                return f.read()
    return b""


def pin(item, data):
    """Keep an entry (its raw bytes). Returns the new pin's id."""
    key = hashlib.sha1(data).hexdigest()[:16]
    entries = [e for e in _load() if e["key"] != key]           # pinning again moves it to the top
    e = {"key": key, "kind": item["kind"]}
    if item["kind"] == "image":
        e.update(ext=item["ext"], dims=item["dims"], size=item["size"])
    entries.insert(0, e)
    os.makedirs(DIR, exist_ok=True)
    with open(_file(e), "wb") as f:
        f.write(data)
    _save(entries)
    return PREFIX + key


def unpin(cid):
    """Forget a pin and delete its file. Returns its bytes (to put back into the history)."""
    key = cid[len(PREFIX):]
    entries = _load()
    data = b""
    for e in entries:
        if e["key"] == key:
            try:
                with open(_file(e), "rb") as f:
                    data = f.read()
                os.remove(_file(e))
            except OSError:
                pass
    _save([e for e in entries if e["key"] != key])
    return data


def hides_from_history(hist, pinned):
    """Is this history entry a copy of a pin? Text: cliphist's preview is the one-line text, cut at
    100 characters with an ellipsis. Images: same type, size and dimensions."""
    for p in pinned:
        if p["kind"] != hist["kind"]:
            continue
        if p["kind"] == "image":
            if (p["ext"], p["dims"], p["size"]) == (hist["ext"], hist["dims"], hist["size"]):
                return True
        else:
            h = hist["label"]
            if h == p["full"] or (h.endswith("…") and p["full"].startswith(h[:-1].rstrip())):
                return True
    return False
