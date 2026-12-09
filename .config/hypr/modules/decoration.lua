hl.config({
    decoration = {
        rounding = 10,

        blur = {
            enabled           = true,
            size              = 5,
            passes            = 3,
            new_optimizations = true,
            ignore_opacity    = true,
            popups            = true, -- right-click menus get the same blur
            -- glass keeps the colour behind it instead of washing to grey (every blurred menu,
            -- panel and card: the design values' light glass relies on it, hypr/scripts/wal-theme.py)
            vibrancy          = 0.2,     -- Hyprland default 0.17; 0.35 was too much
            vibrancy_darkness = 0.0,
        },

        shadow = {
            enabled      = true,
            range        = 15,
            render_power = 3,
            color        = "rgba(1a1a1a56)",
        },
    },
})

-- Same blur behind the bar, launcher and notifications (ignore_alpha = 0: only visible pixels)
for _, ns in ipairs({ "waybar", "rofi", "swaync-notification-window", "swaync-control-center", "swayosd", "snappy-switcher", "sysmon", "^projects$", "^start$", "^chars$", "^clipboard$", "^wallpapers$", "^ask$", "^keybinds$", "^island$", "^shelf$" }) do
    hl.layer_rule({ match = { namespace = ns }, blur = true, ignore_alpha = 0 })
end
-- No blur on waybar's tooltips (blur_popups): Hyprland blurs a padded box around them, ~40px past
-- the card, whatever ignore_alpha says. The tooltip is a solid card instead (waybar/style.css).

-- Notification center drops down from the top (it sits under the bar) instead of rising from the bottom
hl.layer_rule({ match = { namespace = "swaync-control-center" }, animation = "slide top" })

-- Screenshot region picker (slurp): fade in/out instead of sliding from the top.
-- The image itself is captured before the picker appears (scripts/screenshot-region.sh),
-- so the fade never ends up in the screenshot.
hl.layer_rule({ match = { namespace = "^selection$" }, animation = "fade" })
-- hyprpicker's frozen frame must appear/disappear instantly (it looks identical to the screen)
hl.layer_rule({ match = { namespace = "^hyprpicker$" }, no_anim = true })

-- Desktop system-usage widget (sysmon-widget.py): fade in, no slide
hl.layer_rule({ match = { namespace = "sysmon" }, animation = "fade" })
-- Shelf (hypr/scripts/shelf.py) slides in from the right edge
hl.layer_rule({ match = { namespace = "^shelf$" }, animation = "slide right" })
-- Every card and menu (rofi, Start, characters, projects, Alt+Tab, clipboard, wallpapers,
-- Ask Claude) rises from the bottom and settles; the motion itself is layersIn/Out (animations.lua).
-- Start and Spotlight share one spot and this motion, so typing in Start (which hands over to
-- Spotlight) looks like one card changing.
hl.layer_rule({ match = { namespace = "^(rofi|start|chars|projects|snappy-switcher|clipboard|wallpapers|ask|keybinds)$" },
                animation = "slide bottom" })
-- ...except rofi menus opened from a bar pill: they drop down from the bar. rofi has one layer
-- name for every menu, so this rule is off until a bar menu opens: rofi/scripts/menu-lib.sh turns
-- it on just before (hyprctl dispatch 'function() rofi_from_bar:set_enabled(true) end') and off after.
rofi_from_bar = hl.layer_rule({ match = { namespace = "^rofi$" }, animation = "slide top", enabled = false })
-- The cards' invisible click-catchers (a click outside closes the card) never animate, and nor
-- does the one Start puts under an open rofi menu
hl.layer_rule({ match = { namespace = "^(start|chars|projects|clipboard|wallpapers|ask|keybinds|rofi)-backdrop$" }, no_anim = true })
-- Dynamic island (island.py) animates itself; its surface never opens or closes visibly
hl.layer_rule({ match = { namespace = "^island$" }, no_anim = true })
-- Pallas cat (the manul package): it, its hover card, the moth and the treat move every frame: never animate them
hl.layer_rule({ match = { namespace = "^manul(-.*)?$" }, no_anim = true })
