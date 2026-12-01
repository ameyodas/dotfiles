-- How the keys are laid out:
--   Super + key            open or do the thing
--   Super + Shift + key    the bigger / opposite version of that same thing (region -> full screenshot,
--                          maximize -> fullscreen, hide -> unhide, launcher -> palette, go to -> move to)
--   Super + Ctrl + arrows  workspaces
--   Alt + Tab              window switcher (the usual convention); no other Alt shortcuts
-- Exception: Super+Shift+Esc is the system monitor, like Ctrl+Shift+Esc elsewhere.
local mainMod = "SUPER"
local function key(k) return mainMod .. " + " .. k end
local exec = hl.dsp.exec_cmd

hl.bind(key("RETURN"),      exec("kitty"))                    -- terminal
-- Drop-down terminal: Super+` shows/hides one kitty kept in the hidden "scratch" workspace (its session keeps running)
hl.bind(key("grave"), function()
    for _, w in ipairs(hl.get_windows()) do
        if w.class == "kitty-scratch" then
            hl.dispatch(hl.dsp.workspace.toggle_special("scratch"))
            return
        end
    end
    hl.dispatch(hl.dsp.exec_cmd("kitty --class kitty-scratch", {
        workspace = "special:scratch", float = true,
        size = "monitor_w*0.7 monitor_h*0.45", move = "monitor_w*0.15 50",
    }))
end) -- drop-down terminal
hl.bind(key("SHIFT + Escape"), exec("~/.config/hypr/scripts/btop-dropdown.sh")) -- system monitor (btop) drop-down
hl.bind(key("Q"),           hl.dsp.window.close())            -- close active window
hl.bind(key("L"),           exec("sh -c 'pidof hyprlock || hyprlock'")) -- lock screen (only one lock, even if pressed twice)
hl.bind(key("Escape"),      exec("~/.config/waybar/scripts/power-menu.sh")) -- power menu (same as the bar's power button)
hl.bind(key("slash"),       exec("~/.config/rofi/scripts/keybinds.sh"))     -- shortcut cheat sheet
hl.bind(key("E"),           exec("dolphin"))                  -- file manager
hl.bind(key("F"),           hl.dsp.window.fullscreen({ mode = "maximized" }))  -- maximize (keeps the bar and gaps)
hl.bind(key("SHIFT + F"),   hl.dsp.window.fullscreen({ mode = "fullscreen" })) -- true fullscreen
-- Clipboard manager: history + preview/edit. It runs resident (clipboard-manager.service);
-- Super+V just asks it over D-Bus to show/hide (instant). Falls back to starting it if it isn't running.
hl.bind(key("V"), exec([[sh -c 'gdbus call --session --dest dev.ameyo.ClipboardManager --object-path /dev/ameyo/ClipboardManager --method org.freedesktop.Application.Activate "{}" >/dev/null 2>&1 || ~/.config/hypr/scripts/clipboard-manager.py']])) -- clipboard manager
hl.window_rule({ match = { class = "^dev\\.ameyo\\.ClipboardManager$" }, float = true, size = "950 560", center = true,
    border_size = 1, border_color = "rgba(ffffff33)", rounding = 18 }) -- same frame as rofi: faint 1px outline, 18px corners
hl.window_rule({ match = { class = "^dev\\.ameyo\\.ManulSettings$" }, float = true, size = "920 620", center = true,
    border_size = 1, border_color = "rgba(ffffff33)", rounding = 18 }) -- Pallas cat settings (right-click the cat)
hl.bind(key("SHIFT + V"),   exec("~/.config/hypr/scripts/clip-actions.py --menu")) -- do something with the clipboard (Ask Claude, phone, QR, ...)
hl.bind(key("A"),           exec("~/.config/hypr/scripts/ask-claude.py"))  -- Ask Claude about the selected text
hl.window_rule({ match = { class = "^dev\\.ameyo\\.AskClaude$" }, float = true, size = "680 520", center = true,
    border_size = 1, border_color = "rgba(ffffff33)", rounding = 18 })
-- Voice commands: hold Super+G, speak, let go (hypr/scripts/voice.sh; Hex transcribes)
hl.bind(key("G"),           exec("~/.config/hypr/scripts/voice.sh start"))                     -- voice command (hold and speak)
hl.bind(key("G"),           exec("~/.config/hypr/scripts/voice.sh stop"), { release = true }) -- voice command (hold and speak)
hl.bind(key("SPACE"),       exec("~/.config/rofi/scripts/spotlight.sh")) -- Spotlight-style launcher: apps, calculator, files, emoji, web (was: rofi -show drun)
hl.bind(key("SHIFT + SPACE"), exec("~/.config/rofi/scripts/palette.py")) -- command palette: every action and toggle, searchable
hl.bind(key("P"),           hl.dsp.window.pseudo())           -- pseudo-tile (keep the window's own size in its tile)
hl.bind(key("J"),           hl.dsp.window.float({ action = "toggle" })) -- float / tile the window
hl.bind(key("SHIFT + S"),   exec("~/.config/hypr/scripts/screenshot-region.sh full")) -- screenshot of the whole monitor (clipboard + Pictures)
hl.bind(key("S"),           exec("~/.config/hypr/scripts/screenshot-region.sh")) -- screenshot of a region (clipboard + Pictures)
hl.bind("Print",            exec("~/.config/hypr/scripts/screenshot-region.sh")) -- screenshot of a region (Print key)
hl.bind("SHIFT + Print",    exec("~/.config/hypr/scripts/screenshot-region.sh full")) -- screenshot of the whole monitor (Shift+Print)
hl.bind(key("C"),           exec("~/.config/hypr/scripts/colorpick.sh"))  -- color picker (hex to clipboard)
hl.bind(key("X"),           exec("~/.config/hypr/scripts/ocr.sh"))        -- copy text from screen (OCR)
hl.bind(key("R"),           exec("~/.config/hypr/scripts/screenrec.sh"))  -- screen recording (start / stop)
hl.bind(key("I"),           exec("~/.config/hypr/scripts/quicknote.sh"))  -- quick note to ~/Notes/inbox.md
hl.bind(key("T"),           exec("~/.config/rofi/scripts/ssh.sh"))        -- SSH hosts: connect, files, port forwards, keys
hl.bind(key("O"),           exec("systemctl --user kill -s USR1 projects-widget.service")) -- open a project (launcher)
hl.bind(key("H"),           exec("~/.config/hypr/scripts/stash.sh hide")) -- hide the window (minimize)
hl.bind(key("SHIFT + H"),   exec("~/.config/hypr/scripts/stash.sh menu")) -- bring back a hidden window
hl.bind(key("Tab"),         hl.dsp.focus({ workspace = "previous" }))     -- back to the last workspace (again to return)
hl.bind(key("N"),           exec("swaync-client -t -sw"))     -- notification centre
hl.bind(key("Z"),           exec("flatpak run app.zen_browser.zen")) -- Zen browser
hl.bind(key("W"), exec([[sh -c 'gdbus call --session --dest dev.ameyo.WallpaperPicker --object-path /dev/ameyo/WallpaperPicker --method org.freedesktop.Application.Activate "{}" >/dev/null 2>&1 || ~/.config/hypr/scripts/wallpaper-picker.py']])) -- wallpaper picker (live preview, palette, shuffle, favourites)
hl.window_rule({ match = { class = "^dev\\.ameyo\\.WallpaperPicker$" }, float = true, size = "1120 660", center = true,
    border_size = 1, border_color = "rgba(ffffff33)", rounding = 18 })
hl.bind(key("SHIFT + W"),   exec("systemctl --user kill -s USR1 sysmon-widget.service")) -- show / hide the desktop system widget
hl.bind("ALT + Tab",         exec("snappy-switcher next"))     -- switch windows (Alt+Tab)
hl.bind("ALT + SHIFT + Tab", exec("snappy-switcher prev"))     -- switch windows backwards
hl.bind(key("M"),           exec("limusic-app"))              -- music (limusic)

-- Media / brightness keys, with an on-screen pop-up: in the dynamic island when it runs,
-- otherwise swayosd (scripts/osd.py picks), otherwise just the plain change.
local function osd(args) return exec("~/.config/hypr/scripts/osd.py " .. args) end
hl.bind("XF86AudioMute",         osd("volume mute"),        { locked = true })
hl.bind("XF86AudioLowerVolume",  osd("volume -5"),          { locked = true, repeating = true })
hl.bind("XF86AudioRaiseVolume",  osd("volume +5"),          { locked = true, repeating = true })
hl.bind("XF86AudioPlay",         exec("playerctl play-pause"), { locked = true })
hl.bind("XF86MonBrightnessDown", osd("brightness -5"),      { locked = true, repeating = true })
hl.bind("XF86MonBrightnessUp",   osd("brightness +5"),      { locked = true, repeating = true })
-- Caps Lock / Num Lock pop-ups come from swayosd-libinput-backend (system service), no binds needed

-- mainMod + arrows: move focus between windows
hl.bind(key("left"),  hl.dsp.focus({ direction = "left" }))  -- focus the window on the left
hl.bind(key("right"), hl.dsp.focus({ direction = "right" })) -- focus the window on the right
hl.bind(key("up"),    hl.dsp.focus({ direction = "up" }))    -- focus the window above
hl.bind(key("down"),  hl.dsp.focus({ direction = "down" }))  -- focus the window below
-- mainMod + Ctrl + Left/Right: previous / next workspace ("r" = numbered order, empty ones included)
hl.bind(key("CTRL + left"),  hl.dsp.focus({ workspace = "r-1" })) -- previous workspace
hl.bind(key("CTRL + right"), hl.dsp.focus({ workspace = "r+1" })) -- next workspace
hl.bind(key("CTRL + up"), require("modules.overview").toggle) -- workspace overview: every workspace with previews, drag windows between them

-- Switch workspaces with mainMod + [0-9]
-- Move active window to a workspace with mainMod + SHIFT + [0-9]
for i = 1, 10 do
    local k = i % 10 -- 10 maps to key 0
    hl.bind(key(k),              hl.dsp.focus({ workspace = i }))
    hl.bind(key("SHIFT + " .. k), hl.dsp.window.move({ workspace = i }))
end

-- Scroll through existing workspaces with mainMod + scroll
hl.bind(key("mouse_down"), hl.dsp.focus({ workspace = "e+1" }))
hl.bind(key("mouse_up"),   hl.dsp.focus({ workspace = "e-1" }))

-- Mouse Back/Forward side buttons, for every app.
-- The Logitech M650 sends BTN_BACK (mouse:278) / BTN_FORWARD (mouse:277) and no
-- scancode, so it can't be remapped with udev/hwdb, and most apps (Qt, Zen's back)
-- ignore those buttons. Turn them into the universal Alt+Left / Alt+Right for the
-- focused window instead. Terminals are skipped: there Alt+arrows jump words.
local nav_skip = { ["kitty"] = true, ["kitty-scratch"] = true, ["kitty-btop"] = true, ["com.mitchellh.ghostty"] = true, ["org.wezfurlong.wezterm"] = true }
local function nav(dir)
    return function()
        local w = hl.get_active_window()
        if w and not nav_skip[w.class] then
            hl.dispatch(hl.dsp.send_shortcut({ mods = "ALT", key = dir, window = "address:" .. w.address }))
        end
    end
end
hl.bind("mouse:278", nav("Left"))  -- back
hl.bind("mouse:277", nav("Right")) -- forward

-- Move/resize windows with mainMod + LMB/RMB and dragging
hl.bind(key("mouse:272"), hl.dsp.window.drag(),   { mouse = true })
hl.bind(key("mouse:273"), hl.dsp.window.resize(), { mouse = true })

-- Hex dictation (hex-bin). Hex registers these via the GlobalShortcuts portal;
-- Hyprland only fires them when bound here. `global` forwards press AND release,
-- so Hex's hold-to-talk and double-tap-to-lock both work.
hl.bind(key("D"),            hl.dsp.global("anomaly.hex:dictation"))   -- hold to dictate (not Alt: a lone Alt tap focuses Electron/Firefox menu bars and eats the paste)
hl.bind(key("SHIFT + D"),    hl.dsp.global("anomaly.hex:paste-last"))  -- paste last dictation
