"""The picker's card and its CSS, plus the Gtk.Application around it (needs GTK)."""
from gi.repository import Gio, Gtk

from theme_css import Theme
from window import Window

APP_ID = "dev.ameyo.WallpaperPicker"

CSS = """
window.wp {
  /* the card frame (theme_css.LayerCard, shared .card) draws the glass, outline and corners */
  color: @fg;
  font-family: "SF Pro Text";
  font-size: 13px;
}
.side { background: @fill; border: none; box-shadow: none; }
.side entry.search {
  min-height: 34px; border-radius: var(--r-card); border: none; outline: none; box-shadow: none;
  background: @fill; color: @fg; font-weight: 700;
}
.side entry.search > image:first-child { margin-left: 4px; margin-right: 10px; }
.chips button {
  min-height: 26px; padding: 0 12px; border-radius: 999px; border: none; box-shadow: none;
  background: @fill; color: @fg; font-size: 11px; font-weight: 600;
}
.chips button:hover { background: @hover; }
.chips button:checked { background: @selected; color: @fg; }
scrolledwindow, viewport, flowbox { background: transparent; }
flowboxchild { padding: 0; margin: 0; border-radius: var(--r-card); outline: none; background: transparent; }
.wcard { padding: 6px; border-radius: var(--r-card); }
flowboxchild:hover .wcard { background: @hover; }
flowboxchild:selected .wcard { background: @selected; }
flowboxchild:selected { background: transparent; }
.thumb { border-radius: var(--r-chip); }
.wname { color: @fg; font-size: 11px; margin: 6px 2px 1px 2px; }
flowboxchild:selected .wname { color: @fg; font-weight: 600; }
.badge {
  min-width: 20px; min-height: 20px; border-radius: 999px; margin: 6px;
  background: alpha(@bg, 0.6); color: @fg;
  font-family: "tabler-icons"; font-size: 14px;
}
.badge.now { background: @border; color: @bg; }
.count { color: @text3; font-size: 11px; }
.detail { padding: 16px 18px; }
.big { border-radius: var(--r-card); }
.title { font-size: 16px; font-weight: 700; }
.meta { color: @text2; font-size: 12px; }
.section { color: @text3; font-size: 11px; font-weight: 700; letter-spacing: 0.8px; }
.swatch { border-radius: var(--r-chip); min-width: 30px; min-height: 30px; }
button.pill {
  min-height: 32px; padding: 0 16px; border-radius: 999px; border: none; box-shadow: none;
  background: @selected; color: @fg; font-weight: 600;
}
button.pill:hover { background: @hover; }

button.primary { background: @fg; color: @bg; }
button.primary:hover { background: @hover; }
button.danger:hover, button.danger.armed { background: alpha(@red, 0.35); }
button.icon {
  min-width: 32px; min-height: 32px; padding: 0; border-radius: 999px; border: none; box-shadow: none;
  background: @selected; color: @fg;
  font-family: "tabler-icons"; font-size: 16px;
}
button.icon:hover { background: @hover; }
button.icon.on { background: @selected; color: @amber; }
dropdown > button { min-height: 30px; border-radius: 999px; border: none; box-shadow: none;
  background: @selected; color: @fg; padding: 0 12px; }
popover contents { border-radius: var(--r-card); }
.hint { color: @text3; font-size: 11px; }
"""


class App(Gtk.Application):
    def __init__(self, daemon=False):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.daemon, self.theme, self.win = daemon, None, None

    def load_css(self):
        """The shared design values + this card's CSS; cheap, so it runs on every open (a new
        wallpaper's colours show up next time)."""
        if self.theme is None:
            self.theme = Theme(CSS)
        self.theme.load()

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        self.load_css()
        self.win = Window(self)
        self.win.set_hide_on_close(True)

    def do_activate(self):
        if self.daemon:
            self.daemon = False
            return
        if self.win.get_visible():
            self.win.cancel()
            return
        self.load_css()
        self.win.open()

