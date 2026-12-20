"""The snippets card's own CSS (on top of the shared design values in theme_css), in the clipboard
card's look: list on the left, what will be typed on the right."""

CSS = """
window.snip {
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
.sidebar { background: @fill; border: none; box-shadow: none; }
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
.sidebar entry.search > image:first-child { margin-left: 4px; margin-right: 10px; }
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
.sidebar row .key { font-family: "JetBrainsMono Nerd Font Mono"; font-size: 12px; font-weight: 600; }
.sidebar row .what { color: @text3; font-size: 12px; }
/* a transform that doesn't apply to this input: the whole row dimmed, the reason in italics */
.sidebar row.na { opacity: 0.45; }
.sidebar row.na .what { font-style: italic; }
.input { color: @text2; font-family: "JetBrainsMono Nerd Font", monospace; font-size: 11px; }
.sidebar row .lock { color: @text3; font-family: "tabler-icons"; font-size: 12px; }
.count { color: @text3; font-size: 11px; }
.footer { margin: 8px 12px 12px 22px; }

.chips { margin: 0 12px 8px 12px; }
.chips button {
  min-height: 22px;
  padding: 2px 9px 0 9px;
  border-radius: 999px;
  border: none;
  box-shadow: none;
  color: @fg;
  font-size: 11px;
  font-weight: 600;
  background: @fill;
}
.chips button:hover { background: @hover; }
.chips button:checked { background: @selected; color: @fg; border-color: transparent; }

.detail { padding: 14px 16px 14px 16px; }
.title { font-size: 15px; font-weight: 700; margin-top: 2px; }
.meta { color: @text2; font-size: 12px; }
.edited { color: @amber; font-size: 12px; }
.pane { background: @fill; border: none; border-radius: var(--r-card); }
.pane textview, .pane textview text {
  background: transparent;
  color: @fg;
  font-family: "JetBrainsMono Nerd Font", monospace;
  font-size: 12px;
}
.about { color: @text2; font-size: 12px; margin: 4px 2px 0 2px; }
.secret { font-family: "JetBrainsMono Nerd Font", monospace; font-size: 13px; color: @text2; }
entry.cmd {
  min-height: 34px;
  border-radius: var(--r-card);
  background: @fill;
  border: none;
  box-shadow: none;
  outline: none;
  color: @fg;
  font-family: "JetBrainsMono Nerd Font", monospace;
  font-size: 12px;
}
entry.cmd > text > placeholder { color: @text3; }
/* not .error: the GTK theme (Breeze) gives .error a solid background, which showed as a dark band */
.problem { color: @red; font-size: 12px; background: none; }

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
button.icon {
  min-width: 30px;
  min-height: 30px;
  padding: 0;
  border-radius: 999px;
  background: transparent;
  border: none;
  box-shadow: none;
  color: @fg;
  font-family: "tabler-icons";
  font-size: 16px;
}
button.icon:hover { background: @hover; }
button.icon.on { background: @selected; }
.hint { color: @text3; font-size: 11px; margin-left: 2px; }
"""
