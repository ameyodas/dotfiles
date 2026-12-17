"""The picker's look: its CSS on top of the shared theme, and two small widget helpers."""
from gi.repository import Gdk, Gtk

I_SEARCH = ""
TONE_COLOURS = ["#ffc93a", "#f7dece", "#e0bb95", "#bf8f68", "#9b643d", "#594539"]

CSS = """
window.chars, window.chars.background { background: none; background-color: transparent; box-shadow: none; border: none; }
.search { padding: 6px 12px; margin: 8px 6px 2px 6px; }
.search-icon { font-family: "tabler-icons"; font-size: 19.2px; color: @text2; }
entry.search-entry {
  background: none; border: none; box-shadow: none; outline: none; color: @fg; padding: 0;
  font-family: "SF Pro Display"; font-size: 12pt; font-weight: 700; caret-color: @fg; min-height: 32px;
}
entry.search-entry > text > placeholder { color: @text2; font-weight: 400; }
button.tab {
  min-height: 0; padding: 5px 14px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @text2; font-size: 12.5px;
}
button.tab:hover { color: @fg; }
button.tab.on { background: @selected; color: @fg; }
button.chip {
  min-height: 0; padding: 3px 10px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @text2; font-size: 12px;
}
button.chip:hover { color: @fg; }
button.chip.on { background: @selected; color: @fg; }
button.tone {
  min-height: 14px; min-width: 14px; padding: 0; border-radius: 99px; border: 2px solid transparent;
  box-shadow: none; outline: none;
}
button.tone.on { border-color: @fg; }
""" + "".join(f"button.tone{i} {{ background: {c}; }}\n" for i, c in enumerate(TONE_COLOURS)) + """
.cell { border-radius: var(--r-chip); padding: 6px 2px; }
.cell:hover { background: @hover; }
.cell.selected { background: @selected; }
.emo { font-family: "Noto Color Emoji"; font-size: 27px; }
.sym { font-size: 22px; }
.kao { font-size: 14px; padding: 8px 4px; }
.uni-char { font-size: 20px; min-width: 34px; }
.uni-name { font-size: 12px; color: @fg; }
.uni-code { font-size: 11px; color: @text3; font-feature-settings: "tnum"; }
.empty { color: @text3; font-size: 13px; padding: 40px 10px; }
.hairline { background-color: @line; min-height: 1px; }
.peek { font-size: 24px; min-width: 40px; }
.peek.emo { font-size: 24px; }
.peek-name { font-size: 13px; }
.keys { color: @text3; font-size: 11px; }
.backdrop { background-color: rgba(0, 0, 0, 0.01); }
scrolledwindow, scrolledwindow > viewport { background: none; }
scrollbar slider { min-width: 4px; min-height: 24px; margin: 0; }
popover.menu > arrow { background: none; border: none; }
button.item {
  min-height: 0; padding: 6px 10px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; color: @fg; font-size: 13px; font-weight: 400;
}
button.item:hover, button.item:focus { background: @hover; }
button.variant {
  min-height: 0; min-width: 0; padding: 4px; border-radius: var(--r-chip); border: none; box-shadow: none; outline: none;
  background: none; font-family: "Noto Color Emoji"; font-size: 22px;
}
button.variant:hover, button.variant:focus { background: @hover; }
.preview-bg { background: linear-gradient(135deg, #4a4a42, #2b302f 55%, #3d4746); }
"""


def label(text="", css=None, xalign=0.0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, **kw)
    for c in (css or "").split():
        lab.add_css_class(c)
    return lab


def pointer(w):
    w.set_cursor(Gdk.Cursor.new_from_name("pointer"))
    return w
