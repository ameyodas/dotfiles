"""This window's own CSS and the small widgets its panels are built from."""
from gi.repository import Gtk, Pango

from data import U

CSS = """
window.kb {
  /* the card frame (theme_css.LayerCard, shared .card) draws the glass, outline and corners */
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
window.kb.shot > overlay { background: @bg; }
window.kb.shot { background: @glass; }
.head { margin: 18px 24px 6px 24px; }
.title { font-size: 18px; font-weight: 700; }
.sub { color: @text2; font-size: 12px; }
entry.search > image { margin: 0 8px 0 4px; }
entry.search {
  min-height: 32px; min-width: 260px;
  border-radius: var(--r-card);
  background: @fill;
  border: none; outline: none; box-shadow: none;
  color: @fg;
}
.chips button, button.chip {
  min-height: 24px;
  padding: 2px 12px 0 12px;
  border-radius: 999px;
  border: none; box-shadow: none;
  background: @fill;
  color: @fg;
  font-size: 12px; font-weight: 600;
}
.chips button:hover, button.chip:hover { background: @hover; }
.chips button:checked, button.chip:checked { background: @selected; color: @bg; }
.chips .lbl { color: @text3; font-size: 12px; margin-right: 4px; }

/* the keys */
button.key {
  padding: 4px 6px;
  border-radius: var(--r-chip);
  border: 1px solid @line;
  box-shadow: none;
  background: @fill;
  color: @text2;
  min-height: 0; min-width: 0;
}
button.key:hover { background: @hover; }
button.key .cap { font-size: 11px; font-weight: 600; }
button.key .shift { font-size: 9px; color: @text3; }
button.key .desc { font-size: 9px; color: @fg; }
button.key .dot { min-width: 5px; min-height: 5px; border-radius: 999px; background: @border; }
button.key.bound { background: @selected; color: @fg; border-color: @line; }
button.key.bound:hover { background: @hover; }
button.key.off .desc { color: @text3; text-decoration: line-through; }
button.key.modon { background: @border; color: @bg; }
button.key.modon .shift { color: @glass; }
button.key.dim { opacity: 0.30; }
button.key.match { border-color: @border; }
button.key.selected { border: 1.5px solid @fg; }
button.key.flash { background: @border; }
.extra { margin-top: 6px; }
.extra flowboxchild { min-height: 0; }
selection, entry selection, text selection { background: @selected; color: @fg; }
.extra .lbl { color: @text3; font-size: 11px; margin-right: 4px; }
button.key.pill { padding: 3px 9px 2px 9px; border-radius: 999px; }
button.key.pill .cap { font-size: 11px; font-weight: 500; }

/* the panel under the board */
.panel {
  margin: 10px 24px 16px 24px;
  background: @fill;
  border-radius: var(--r-card);
  padding: 12px 14px;
}
.panel .ptitle { font-size: 14px; font-weight: 700; }
.panel .hint { color: @text3; font-size: 12px; }
.panel list, .panel scrolledwindow, .panel viewport { background: transparent; }
.panel row { padding: 4px 6px; border-radius: var(--r-chip); background: transparent; }
.panel row:hover { background: @hover; }
.combo {
  font-family: "JetBrainsMono Nerd Font Propo", monospace; font-size: 11px;
  background: @selected; border-radius: var(--r-chip); padding: 2px 8px;
}
.group { color: @text3; font-size: 11px; }
.code { color: @text3; font-size: 11px; font-style: italic; }
.rowoff .rdesc { color: @text3; text-decoration: line-through; }
button.pill {
  min-height: 28px; padding: 0 14px;
  border-radius: 999px; border: none; box-shadow: none;
  background: @selected;
  color: @fg; font-weight: 600;
}
button.pill:hover { background: @hover; }
button.primary { background: @fg; color: @bg; }
button.primary:hover { background: @hover; }
button.danger:hover { background: alpha(@red, 0.28); }
button.icon {
  min-width: 28px; min-height: 28px; padding: 0;
  border-radius: 999px; border: none; box-shadow: none;
  background: transparent; color: @fg;
  font-family: "tabler-icons"; font-size: 16px;
}
button.icon:hover { background: @hover; color: @fg; }
button.icon.danger:hover { background: alpha(@red, 0.28); }
.panel entry {
  min-height: 30px; border-radius: var(--r-chip);
  background: @fill; border: none; box-shadow: none; color: @fg;
}
.panel .flbl { color: @text2; font-size: 12px; }
.panel dropdown > button { min-height: 28px; border-radius: var(--r-chip); background: @fill; border: none; box-shadow: none; }
.panel checkbutton { font-size: 12px; }
.warn { color: @amber; font-size: 12px; }
.err { color: @red; font-size: 12px; }
button.rec { font-family: "JetBrainsMono Nerd Font Propo", monospace; min-width: 220px; }
button.rec.on { background: alpha(@red, 0.30); }
.toast {
  margin-bottom: 22px; padding: 6px 8px 6px 16px;
  border-radius: 999px;
  background: @solid;
  border: 1px solid @line;
}
switch { min-height: 18px; background: @selected; border: none; box-shadow: none; }
switch:checked { background: @selected; }
switch > slider { background: @fg; border: none; box-shadow: none; }
switch:checked > slider { background: @bg; }
flowboxchild { padding: 0; background: transparent; }
"""


def label(text="", cls=None, xalign=0.0, **kw):
    lbl = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in ([cls] if isinstance(cls, str) else cls or []):
        lbl.add_css_class(c)
    return lbl


def button(text, cls=(), cb=None, tip=None):
    b = Gtk.Button(label=text)
    for c in cls:
        b.add_css_class(c)
    if cb:
        b.connect("clicked", lambda *_: cb())
    if tip:
        b.set_tooltip_text(tip)
    return b


class KeyButton(Gtk.Button):
    def __init__(self, place, width, height, cap, shifted=""):
        super().__init__()
        self.place = place
        self.add_css_class("key")
        self.set_focusable(False)
        self.set_size_request(width, height)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        top = self.top = Gtk.Box(spacing=4)
        self.cap = label(cap, "cap")
        top.append(self.cap)
        if shifted:
            top.append(label(shifted, "shift"))
        top.append(Gtk.Box(hexpand=True))
        self.dot = Gtk.Box(valign=Gtk.Align.CENTER)
        self.dot.add_css_class("dot")
        top.append(self.dot)
        box.append(top)
        self.desc = label("", "desc", wrap=True, lines=3 if height > U else 2, ellipsize=Pango.EllipsizeMode.END,
                          wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=1, hexpand=True, valign=Gtk.Align.START)
        box.append(self.desc)
        self.set_child(box)

    def show_state(self, desc, classes, dot):
        for c in ("bound", "off", "modon", "dim", "match", "selected"):
            self.remove_css_class(c)
        for c in classes:
            self.add_css_class(c)
        self.desc.set_text(desc)
        self.desc.set_visible(bool(desc))
        self.dot.set_visible(dot)
