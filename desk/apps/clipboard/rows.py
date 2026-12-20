"""One row of the history list: icon / thumbnail / colour swatch plus the label."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from detect import clip  # noqa: E402
from history import small_thumb  # noqa: E402

# list icon (Tabler icons) and preview title per kind of text
KIND_ICON = {"url": "\ueade", "colour": "\ueb01", "path": "\ufaf7", "email": "\ueae5",
             "commit": "\ueab3", "error": "\uea05", None: "\ueb6e"}   # link palette folder-open mail git-commit alert-circle notes


_swatch_css = set()


def swatch_widget(rgb, css_class):
    """A small rounded box filled with a colour (one CSS class per colour, added on first use)."""
    hexs = "%02x%02x%02x" % rgb
    w = Gtk.Box()
    w.add_css_class(css_class)
    w.add_css_class("c-" + hexs)
    if hexs not in _swatch_css:
        _swatch_css.add(hexs)
        prov = Gtk.CssProvider()
        prov.load_from_string(f".c-{hexs} {{ background: #{hexs}; border: 1px solid alpha(#ffffff, 0.15); }}")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
    return w


def make_row(item):
    box = Gtk.Box(spacing=10)
    if item["kind"] == "image":
        try:
            pic = Gtk.Image.new_from_file(small_thumb(item))
        except Exception:
            pic = Gtk.Image.new_from_icon_name("image-x-generic")
        pic.set_pixel_size(32)
        pic.add_css_class("thumb")
        box.append(pic)
        lab = Gtk.Label(label=f"Image  ·  {item['dims']}", xalign=0, hexpand=True)
    else:
        c = clip.classify(item["label"], deep=False)
        kind = item["tkind"] = c[0] if c else None
        rgb = clip.colour(item["label"].strip())[0] if kind == "colour" else None
        if rgb:
            icon = swatch_widget(rgb, "swatch")
            icon.set_valign(Gtk.Align.CENTER)
        else:
            icon = Gtk.Label(label=KIND_ICON.get(kind, "notes"))
            icon.add_css_class("kind")
            icon.set_size_request(32, -1)
        box.append(icon)
        lab = Gtk.Label(label=item["label"], xalign=0, hexpand=True)
    lab.set_ellipsize(Pango.EllipsizeMode.END)
    lab.set_max_width_chars(30)
    box.append(lab)
    if item.get("pinned"):
        pin = Gtk.Label(label="\uec9c")   # Tabler pin
        pin.add_css_class("pin")
        box.append(pin)
    badge = Gtk.Label(visible=False, valign=Gtk.Align.CENTER)   # its place in the paste queue, when marked
    badge.add_css_class("mark")
    box.append(badge)
    row = Gtk.ListBoxRow()
    row.set_child(box)
    row.item = item
    row.badge = badge
    return row
