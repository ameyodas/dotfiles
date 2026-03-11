-- WezTerm configuration
local wezterm = require 'wezterm'
local act = wezterm.action
local config = wezterm.config_builder()

-- Working directory
config.default_cwd = "~/dev"

-- Shell
config.default_prog = { "/usr/bin/fish", "-l" }

-- Scrollback
config.scrollback_lines = 5000

-- Appearance
config.color_scheme = "MaterialDarker"

config.font = wezterm.font_with_fallback {
    "Hack Nerd Font",
    "Noto Color Emoji", -- emoji support
}
config.font_size = 11.0

config.window_background_opacity = 0.925
config.colors = {
    background = "#1e212b", -- smooth dark bluish-gray
}

-- Window behavior
config.initial_cols = 120
config.initial_rows = 32
config.enable_tab_bar = false

-- Enable full window frame + title bar
config.window_decorations = "TITLE | RESIZE"

-- Optional: style window frame/title
config.window_frame = {
    font = wezterm.font { family = "Noto Sans", weight = "Regular" },
    font_size = 11.0,
    active_titlebar_bg = "#1e212b",
    inactive_titlebar_bg = "#181a20",
}

config.window_padding = {
    left = 6,
    right = 6,
    top = 4,
    bottom = 4,
}

-- Cursor
config.default_cursor_style = "BlinkingBar"
config.cursor_blink_rate = 600

-- Optional: keymaps
config.disable_default_key_bindings = false

return config
