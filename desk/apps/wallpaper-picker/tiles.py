"""Thumbnails and the grid tile: centre-cropped JPEG cache plus the Card widget (needs GTK)."""
import os

from gi.repository import GdkPixbuf, GLib, Gtk

from library import CACHE, WALLS, pretty

THUMB, PREVIEW = (432, 243), (960, 540)


def cover_jpeg(src, dst, size):
    """Centre-cropped thumbnail at `size` (keeps the 16:9 cards sharp and fast)."""
    if os.path.exists(dst):
        return dst
    try:
        _fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(src)
        tw, th = size
        s = max(tw / w, th / h)
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(src, max(tw, round(w * s)), max(th, round(h * s)), False)
        x, y = (pb.get_width() - tw) // 2, (pb.get_height() - th) // 2
        sub = pb.new_subpixbuf(x, y, tw, th)
        if sub.get_has_alpha():
            # JPEG has no alpha: flatten onto black first (saving RGBA straight to JPEG
            # came out greyscale for the PNG wallpapers that carry an alpha channel)
            flat = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, tw, th)
            flat.fill(0x000000FF)
            sub.composite(flat, 0, 0, tw, th, 0, 0, 1, 1, GdkPixbuf.InterpType.BILINEAR, 255)
            sub = flat
        sub.savev(dst, "jpeg", ["quality"], ["88"])
        return dst
    except GLib.Error:
        return None


def cache_path(name, kind):
    try:
        mt = int(os.path.getmtime(os.path.join(WALLS, name)))
    except OSError:
        mt = 0
    return os.path.join(CACHE, kind, f"{name}.{mt}.jpg")


class Card(Gtk.FlowBoxChild):
    def __init__(self, name):
        super().__init__()
        self.name = name
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.add_css_class("wcard")
        ov = Gtk.Overlay()
        self.pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                               width_request=THUMB[0] // 2, height_request=THUMB[1] // 2)
        self.pic.add_css_class("thumb")
        self.pic.set_overflow(Gtk.Overflow.HIDDEN)
        ov.set_child(self.pic)
        self.now = Gtk.Label(label="\uea5e", halign=Gtk.Align.START, valign=Gtk.Align.START, visible=False,
                             tooltip_text="Current wallpaper")
        self.now.add_css_class("badge")
        self.now.add_css_class("now")
        self.star = Gtk.Label(label="\ueb2e", halign=Gtk.Align.END, valign=Gtk.Align.START, visible=False)
        self.star.add_css_class("badge")
        ov.add_overlay(self.now)
        ov.add_overlay(self.star)
        box.append(ov)
        lab = Gtk.Label(label=pretty(name), xalign=0, ellipsize=3)
        lab.add_css_class("wname")
        box.append(lab)
        self.set_child(box)

    def set_thumb(self, path):
        if path:
            self.pic.set_filename(path)

