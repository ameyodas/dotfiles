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
for _, ns in ipairs({ "waybar", "rofi", "swaync-notification-window", "swaync-control-center", "swayosd", "snappy-switcher", "sysmon", "^projects$", "^island$" }) do
    hl.layer_rule({ match = { namespace = ns }, blur = true, ignore_alpha = 0 })
end
-- Waybar's tray menus are popups of the bar: blur them too (they only show their visible pixels)
hl.layer_rule({ match = { namespace = "waybar" }, blur_popups = true })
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

-- Alt+Tab switcher: quick fade instead of sliding in
hl.layer_rule({ match = { namespace = "snappy-switcher" }, animation = "fade" })

-- Desktop system-usage widget (sysmon-widget.py): fade in, no slide
hl.layer_rule({ match = { namespace = "sysmon" }, animation = "fade" })
-- Projects launcher (Super+O, projects-widget.py): no rule of its own, so it slides in and out
-- like rofi and the Super+V window (layersIn/layersOut). Its invisible click-catcher doesn't animate.
hl.layer_rule({ match = { namespace = "^projects-backdrop$" }, no_anim = true })
-- Dynamic island (island.py) animates itself; its surface never opens or closes visibly
hl.layer_rule({ match = { namespace = "^island$" }, no_anim = true })
-- Pallas cat (the manul package): it, its hover card, the moth and the treat move every frame: never animate them
hl.layer_rule({ match = { namespace = "^manul(-.*)?$" }, no_anim = true })
