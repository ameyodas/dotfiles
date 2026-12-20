"""The clipboard card's own CSS (on top of the shared design values in theme_css)."""

CSS = """
window.clip {
  /* the card frame (theme_css.LayerCard, shared .card) draws the glass, outline and corners */
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
.sidebar {
  background: @fill;
  border: none;            /* GTK's theme gives .sidebar its own edge line */
  box-shadow: none;
}
.sidebar entry.search, .sidebar searchentry {
  margin: 14px 12px 10px 12px;
  min-height: 34px;
  border-radius: var(--r-card);
  background: @fill;
  border: none;
  outline: none;
  box-shadow: none;
  color: @fg;
  font-weight: 700;
}
/* the placeholder is a hint, not text: faint and regular weight, as in Spotlight (the typed text stays bold) */
.sidebar entry.search > text > placeholder, .sidebar searchentry > text > placeholder { color: @text3; font-weight: 400; }
.sidebar entry.search > image:first-child { margin-left: 4px; margin-right: 10px; }   /* room between the magnifier and the text */
.sidebar list, .sidebar scrolledwindow, .sidebar viewport { background: transparent; }
.sidebar row {
  margin: 1px 12px;
  padding: 7px 10px;
  border-radius: var(--r-card);
  background: transparent;
  outline: none;
}
.sidebar row:hover { background: @hover; }
.sidebar row:selected { background: @selected; color: @fg; }
.sidebar row .kind { color: @text3; font-family: "tabler-icons"; font-size: 16px; }
.sidebar row image.thumb { border-radius: var(--r-chip); }
.sidebar row .mark { color: @bg; background: @fg; border-radius: 9px; min-width: 18px; padding: 0 5px;
                    font-size: 11px; font-weight: 700; }   /* marked for the paste queue: its number */
.sidebar row .pin { color: @text3; font-family: "tabler-icons"; font-size: 13px; }   /* pinned: kept until unpinned */
button.icon.on { color: @fg; background: @selected; }   /* the pin button while the entry is pinned */
.count { color: @text3; font-size: 11px; margin: 8px 22px 14px 22px; }

.detail { padding: 14px 16px 14px 16px; }
.title { font-size: 15px; font-weight: 700; margin-top: 2px; }
.meta { color: @text2; font-size: 12px; }
.edited { color: @amber; font-size: 12px; }
.pane {
  background: @fill;
  border: none;
  border-radius: var(--r-card);
}
.pane textview, .pane textview text {
  background: transparent;
  color: @fg;
  font-family: "JetBrainsMono Nerd Font", monospace;
  font-size: 12px;
}
.pane picture { margin: 10px; }
.empty { color: @text3; font-size: 13px; }

button.pill {
  min-height: 30px;
  padding: 0 16px;
  border-radius: 999px;
  background: @selected;
  border: none;
  box-shadow: none;
  color: @fg;
  font-weight: 600;
}
button.pill:hover { background: @hover; }
button.primary { background: @fg; color: @bg; border-color: transparent; }
button.primary:hover { background: @hover; }
button.danger:hover { background: alpha(@red, 0.28); }
.hint { color: @text3; font-size: 11px; margin-left: 2px; }
.chips { margin: 0 12px 8px 12px; }
.chips button {
  min-height: 22px;
  padding: 2px 9px 0 9px;     /* same 24px, text 1px lower: GTK centres the font's line box, which
                                 leaves capitals sitting high, so this centres them by eye */
  border-radius: 999px;
  border: none;
  box-shadow: none;
  color: @fg;
  font-size: 11px;
  font-weight: 600;
}
.chips button { background: @fill; }
.chips button:hover { background: @hover; }
.chips button:checked { background: @selected; color: @fg; border-color: transparent; }
button.icon {
  min-width: 30px;
  min-height: 30px;
  padding: 0;
  border-radius: 999px;
  background: @selected;
  border: none;
  box-shadow: none;
  color: @fg;
  font-family: "tabler-icons";
  font-size: 16px;
}
button.icon:hover { background: @hover; }
button.icon.danger:hover { background: alpha(@red, 0.28); }
.footer { margin: 8px 12px 12px 22px; }
.footer .count { margin: 0; }
button.link {
  min-height: 22px;
  padding: 0 8px;
  border-radius: var(--r-chip);
  background: transparent;
  border: none;
  box-shadow: none;
  color: @text2;
  font-size: 11px;
}
button.link:hover { background: alpha(@red, 0.18); color: @fg; }
button.link.armed { background: alpha(@red, 0.35); color: @fg; }   /* pressed once: press again to delete */

/* what this entry is + what fits it (clip-actions.py) */
.smart button.mini, .smart menubutton > button {
  min-height: 23px;
  padding: 3px 12px 0 12px;   /* 26px tall, text 1.5px lower so it looks centred (see .chips) */
  border-radius: 999px;
  background: @fill;
  border: none;
  box-shadow: none;
  color: @fg;
  font-size: 12px;
  font-weight: 600;
}
.smart button.mini:hover, .smart menubutton > button:hover { background: @hover; }
.smart menubutton > button { background: @selected; }
.sidebar row .swatch { min-width: 14px; min-height: 14px; margin: 0 9px; border-radius: 999px; }
.title-swatch { min-width: 18px; min-height: 18px; border-radius: var(--r-chip); margin-top: 3px; }
popover.askmenu > contents {
  background: @solid;
  border: 1px solid @line;
  border-radius: var(--r-card);
  padding: 6px;
}
popover.askmenu button {
  background: transparent;
  border: none;
  box-shadow: none;
  border-radius: var(--r-chip);
  padding: 6px 12px;
  color: @fg;
  font-weight: 500;
}
popover.askmenu button:hover { background: @hover; }
"""
