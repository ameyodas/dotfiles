# This machine's Herdr setup

Desktop: Hyprland (Lua config in ~/dev/personal/dotfiles/.config/hypr), pywal colours from the wallpaper,
global blur (size 5, 3 passes), 10px rounding, faint `#ffffff33` outlines on rofi/panels,
kitty at 0.7 background opacity with Hack Nerd Font 11pt. Herdr should look like part of it.

## Glass layout (`layouts/glass.json`, the one in use)

- Cloned from `main` (0.1.18). Root: `theme: "wal"`, `window_blur: true`,
  `terminal_opacity: 0.6`, Hack Nerd Font 14.67px (= kitty 11pt) weight 500 (readability under the fade),
  `terminal_padding: [13, 20]` (= kitty's 10pt/15pt). Pane frame `background` is
  `#00000000` so the terminal's own translucency is all that sits over the canvas.
- Transparency lives in the theme, not the layout: alpha in `themes/*.json` `colors` works
  (tested), so don't hard-code hex in the layout's `colors` or it stops following the wallpaper.

## `themes/wal.json` is generated: don't hand-edit

Written by `~/.config/hypr/scripts/wal-herdr.py` (in dotfiles), run from `wal-border.py`
on every `walset <wallpaper>`. Text colours = pywal's with lightness × one gain (fg → near-white) to make up for the window fade; `OPACITY` there must equal the `glass-herdr` rule's active opacity;
canvas = bg @30%, chrome = bg @50%, surface = bg @40%, hover/selected/raised = fg @8/13/10%,
border `#ffffff33`, accent = the Hyprland active-border tint (opaque). Change the look by
editing that script, then run it.

## The blur comes from Hyprland, not Herdr

Herdr's `window_blur` only works through the KDE blur protocol (`org_kde_kwin_blur`), which
Hyprland doesn't implement, so on Hyprland the window stays opaque even after a restart, and
the alpha in the theme never reaches the desktop (checked with `grim`: solid `#0a0d10`). The glass is a
Hyprland window rule `glass-herdr` (opacity `0.7 0.65`, kitty's tint) in
~/dev/personal/dotfiles/.config/hypr/hyprland.lua. That fades the whole window, text included; change
the strength there. `window_blur` and the theme's alpha are left in place in case a later
Herdr makes the window itself transparent on Hyprland (then lower or drop that rule).

## Notes

- `herdr-app shot` composites onto a dark base, so it can't show the blur; check by eye.
- Back to stock: `ctrl-shift-l` (or `layout.switch {name: "main"}`).
- Default shell: login fish via `shell = ["/usr/bin/fish", "-l"]` in ~/.config/herdr-core/config.toml (system login shell is still bash).

## In the dotfiles repo

`~/.config/herdr-app` and `~/.config/herdr-core` are symlinks into `~/dev/personal/dotfiles/.config/`.
Only `layouts/glass.json`, `settings.json` and this file are tracked (plus herdr-core's
`config.toml`); `herdr-app/.gitignore` lists them and ignores everything else (Herdr's state,
shipped files, and the generated `themes/wal.json`). To track another file, add a `!/path`
line there.
