"""cliphist access: the history list, decoded entries and the thumbnail cache. Pinned entries
(pins.py) come first in entries() and decode like any other."""
import os
import re
import subprocess

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

import pins  # noqa: E402

THUMBS = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "cliphist-thumbs")
IMG_RE = re.compile(r"^\[\[ binary data ([0-9.]+ [KMG]?i?B) ([a-z0-9]+) ([0-9]+)x([0-9]+) \]\]$")
URL_RE = re.compile(r"^(https?://|www\.)\S+$", re.I)


def run(args, data=None):
    return subprocess.run(args, input=data, capture_output=True).stdout


def history():
    """cliphist list -> [{id, kind, preview, ext, dims, size}] newest first."""
    out = run(["cliphist", "list"]).decode("utf-8", "replace")
    items = []
    for line in out.splitlines():
        cid, _, text = line.partition("\t")
        if not cid.isdigit() or text.startswith("<meta http-equiv="):
            continue
        m = IMG_RE.match(text)
        if m:
            items.append({"id": cid, "kind": "image", "preview": text, "size": m.group(1),
                          "ext": m.group(2), "dims": f"{m.group(3)}×{m.group(4)}"})
        else:
            label = " ".join(text.split())
            if label:
                items.append({"id": cid, "kind": "text", "preview": text, "label": label})
    return items


def entries():
    """What the list shows: pinned entries first, then the history without copies of them."""
    pinned = pins.items()
    return pinned + [h for h in history() if not pins.hides_from_history(h, pinned)]


def small_thumb(item, size=72):
    """Square, centre-cropped thumbnail (cached) so every row is the same size."""
    small = os.path.join(THUMBS, "small", f"{item['id']}.png")
    if not os.path.exists(small):
        os.makedirs(os.path.dirname(small), exist_ok=True)
        pb = GdkPixbuf.Pixbuf.new_from_file(thumb_path(item))
        w, h = pb.get_width(), pb.get_height()
        side = min(w, h)
        pb = pb.new_subpixbuf((w - side) // 2, (h - side) // 2, side, side)
        pb.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR).savev(small, "png", [], [])
    return small


def link_target(item):
    """'url' / 'path' / None for a text entry (single line only)."""
    if item["kind"] != "text":
        return None
    t = item["label"].strip()
    if " " in t:
        return None
    if URL_RE.match(t):
        return "url"
    if t.startswith(("/", "~/")) and os.path.exists(os.path.expanduser(t)):
        return "path"
    return None


def decode(cid):
    if pins.is_pin(cid):
        return pins.read(cid)
    return run(["cliphist", "decode"], f"{cid}\t\n".encode())


def thumb_path(item):
    if item.get("file"):                                # a pin: its own file
        return item["file"]
    os.makedirs(THUMBS, exist_ok=True)
    path = os.path.join(THUMBS, f"{item['id']}.{item['ext']}")
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        with open(path, "wb") as f:
            f.write(decode(item["id"]))
    return path

