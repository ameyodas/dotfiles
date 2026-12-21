-- Ported from hyprland.conf (pre-0.57 hyprlang config).
-- See https://wiki.hypr.land/configuring/

------------------
---- MONITORS ----
------------------
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })

-- Dual monitor example on G15 Strix
-- eDP-1 is the built in monitor while DP-1 is external
-- Both monitors here are at 1440 and 165Hz
-- DP-1 is on the left and eDP-1 is on the right
-- hl.monitor({ output = "DP-1",  mode = "2560x1440@165", position = "0x0",    scale = 1 })
-- hl.monitor({ output = "eDP-1", mode = "2560x1440@165", position = "2560x0", scale = 1 })

-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------
hl.env("QT_QPA_PLATFORMTHEME", "kde")
-- KDE apps (Dolphin's "Open with" and double-click defaults) need an applications menu, and
-- there is no hyprland-applications.menu: use the one archlinux-xdg-menu ships
hl.env("XDG_MENU_PREFIX", "arch-")
hl.env("XCURSOR_THEME", "GoogleDot-Black") -- same cursor in every app (GTK, Qt and X11 too)
hl.env("XCURSOR_SIZE", "22")
hl.env("PATH", os.getenv("HOME") .. "/.local/bin:" .. (os.getenv("PATH") or ""))

require("modules.exec")

-------------------
---- GENERAL ----
-------------------
-- keyboard layout(s), comma-separated (setup.sh asks). A single layout is listed twice on purpose:
-- when Hyprland presses keys for us (pasting, the mouse's back/forward buttons) apps are told Num Lock
-- is off, and stepping between two identical copies is what makes Hyprland send them the real state
-- again (desk/actions/relock.sh). Typing and shortcuts are the same on both copies.
local KB_LAYOUT = "us"
hl.config({
    input = {
        kb_layout  = KB_LAYOUT:find(",") and KB_LAYOUT or (KB_LAYOUT .. "," .. KB_LAYOUT),
        kb_variant = "",
        kb_model   = "",
        kb_options = "",
        kb_rules   = "",

        follow_mouse = 1,

        touchpad = {
            natural_scroll = true,
            scroll_factor = 0.25,  -- scroll distance per swipe; 1.0 (Hyprland's default) was far too fast
        },

        sensitivity = 0, -- -1.0 - 1.0, 0 means no modification.

        numlock_by_default = true,
    },

    general = {
        gaps_in     = 4,
        gaps_out    = 10,
        border_size = 2,
        -- border tint follows the wallpaper (desk/theme/theme-border.py -> ~/.cache/wal/colors-hyprland.lua)
        col = (function()
            local ok, c = pcall(dofile, os.getenv("HOME") .. "/.cache/wal/colors-hyprland.lua")
            if ok and type(c) == "table" then return c end
            return { active_border = "rgba(255,255,255,0.5)" } -- fallback: the original white border
        end)(),
        layout = "dwindle",
    },

    misc = {
        disable_hyprland_logo = true,
    },

    cursor = {
        hide_on_key_press = true, -- pointer disappears while typing, comes back when the mouse moves
    },

    dwindle = {
        -- pseudotile is bound to mainMod + P in binds
        preserve_split = true,
    },

    master = {
        new_status = "master",
    },
})

-- Touchpad: three-finger swipe left/right moves to the next / previous workspace
-- (the content follows your fingers; let go early to snap back).
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

require("modules.decoration")
require("modules.animations")

-- Ignore maximize requests from apps (e.g. kitty), so new windows tile
-- instead of covering the workspace.
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})

-- File picker dialogs: float them at a sensible size instead of tiling
-- them as a full-height column.
for _, m in ipairs({
    { class = "^(xdg-desktop-portal-gtk|org.freedesktop.impl.portal.desktop.kde|zenity|org.kde.kdialog)$" },
    { title = "^(Open|Open File|Open Files|Open Folder|Select File|Select Files|Choose Files?|File Upload|Save|Save As|Save File|Export|Import|Upload|Select a File|Select Folder).*" },
}) do
    hl.window_rule({
        match  = m,
        float  = true,
        size   = "monitor_w*0.55 monitor_h*0.6",
        center = true,
    })
end

-- Glass look for the GTK file picker: slight transparency so the blur shows through, matching
-- kitty/rofi. Values are "active inactive". Dolphin and the KDE file picker get their glass from
-- the Darkly style instead (translucent sidebar and view, solid text: seed/.config/darklyrc).
hl.window_rule({
    name    = "glass-file-browsers",
    match   = { class = "^(xdg-desktop-portal-gtk)$" },
    opacity = "0.88 0.82",
})

-- Same glass for the Herdr app. Its own `window_blur` needs the KDE blur protocol, which
-- Hyprland doesn't have, so the window is opaque; window opacity lets Hyprland's blur through.
-- (Herdr's colours follow the wallpaper: desk/theme/theme-herdr.py.)
hl.window_rule({
    name    = "glass-herdr",
    match   = { class = "^(herdr-app)$" },
    -- same tint as kitty's background_opacity 0.7 (but text fades too). Unfocused stays the
    -- same, like kitty: any lower and the faded text gets hard to read.
    opacity = "0.7 0.7",
})

-- Example window rules (old windowrulev2 examples)
-- hl.window_rule({ match = { class = "^(kitty)$" }, float = true })
-- hl.window_rule({ match = { class = "^(kitty)$" }, opacity = "0.8 0.8" })

require("modules.workspaces") -- which app opens on which workspace
require("modules.palette")    -- command palette; before binds, so it can run any keybind
require("modules.binds")
