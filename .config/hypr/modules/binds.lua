-- How the keys are laid out:
--   Super + key            open or do the thing
--   Super + Shift + key    the bigger / opposite version of that same thing (region -> full screenshot,
--                          maximize -> fullscreen, hide -> unhide, launcher -> palette, go to -> move to)
--   Super + Ctrl + arrows  workspaces
--   Alt + Tab              window switcher (the usual convention); no other Alt shortcuts
-- Exception: Super+Shift+Esc is the system monitor, like Ctrl+Shift+Esc elsewhere.
--
-- Where the binds are:
--   ~/.config/hypr/keybinds.json   the plain ones (a command or a dispatcher). Edit them there or in
--                                  the keyboard window (Super+/, desk/apps/keybinds.py).
--   below                          the ones that are code: Lua functions, the workspace loop, Hex.
-- Every bind has a description, so `hyprctl binds -j`, the cheat sheet and the palette all show it.
local mainMod = "SUPER"
local function key(k) return mainMod .. " + " .. k end
local exec = hl.dsp.exec_cmd

local function notify(msg)
    hl.exec_cmd("notify-send -u critical -a Keybinds -i dialog-error 'Keyboard shortcuts' '" .. msg:gsub("'", "'\\''") .. "'")
end

-- ---------------------------------------------------------------------------------------------
-- keybinds.json
-- ---------------------------------------------------------------------------------------------
local DATA = os.getenv("HOME") .. "/.config/hypr/keybinds.json"

local function action(b)
    if type(b.exec) == "string" then return exec(b.exec) end
    if type(b.dsp) ~= "string" then error("needs \"exec\" or \"dsp\"", 0) end
    local f = hl.dsp
    for part in b.dsp:gmatch("[^.]+") do
        f = type(f) == "table" and f[part] or nil
    end
    if type(f) ~= "function" then error("no dispatcher hl.dsp." .. b.dsp, 0) end
    if b.arg ~= nil then return f(b.arg) end
    return f()
end

local function load_binds()
    local f = io.open(DATA, "r")
    if not f then return nil, "can't open " .. DATA end
    local text = f:read("a")
    f:close()
    local data, err = require("modules.json").decode(text)
    if not data then return nil, "keybinds.json, " .. err end
    if type(data.binds) ~= "table" then return nil, "keybinds.json has no \"binds\" list" end
    return data.binds
end

local list, err = load_binds()
if list then
    local bad = {}
    for i, b in ipairs(list) do
        if b.enabled ~= false then
            local ok, e = pcall(function()
                if type(b.keys) ~= "string" or b.keys == "" then error("no \"keys\"", 0) end
                local opts = {}
                for k, v in pairs(type(b.opts) == "table" and b.opts or {}) do opts[k] = v end
                opts.description = b.desc
                hl.bind(b.keys, action(b), opts)
            end)
            if not ok then bad[#bad + 1] = string.format("#%d %s: %s", i, tostring(b.keys), e) end
        end
    end
    if #bad > 0 then notify("Skipped in keybinds.json:\n" .. table.concat(bad, "\n")) end
else
    -- keep a way in to fix it: a terminal and the keyboard window
    notify(err .. "\nOnly Super+Enter and Super+/ are bound.")
    hl.bind(key("RETURN"), exec("kitty"), { description = "Terminal" })
    hl.bind(key("slash"), exec("~/.local/bin/desk keybinds"), { description = "Keyboard shortcuts" })
end

-- Key capture for the keyboard window: while it records a new shortcut, Hyprland is put in this
-- empty submap so every combination reaches the window instead of running. Esc leaves it.
hl.define_submap("keycapture", function()
    hl.bind("Escape", hl.dsp.submap("reset"))
end)

-- ---------------------------------------------------------------------------------------------
-- Binds that are code
-- ---------------------------------------------------------------------------------------------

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
end, { description = "Drop-down terminal" })


-- Voice commands: hold Super+G, speak, let go (desk/actions/voice.sh; Hex transcribes)
hl.bind(key("G"), exec("~/.local/bin/desk voice start"), { description = "Voice command (hold and speak)" })
hl.bind(key("G"), exec("~/.local/bin/desk voice stop"), { release = true, description = "Voice command (hold and speak)" })

hl.bind(key("CTRL + up"), require("modules.overview").toggle,
    { description = "Workspace overview (drag windows between workspaces)" })

-- Super + [0-9]: go to workspace; Super + Shift + [0-9]: move the window there
for i = 1, 10 do
    local k = i % 10 -- 10 maps to key 0
    hl.bind(key(k),              hl.dsp.focus({ workspace = i }),       { description = "Go to workspace " .. i })
    hl.bind(key("SHIFT + " .. k), hl.dsp.window.move({ workspace = i }), { description = "Move window to workspace " .. i })
end

-- Mouse Back/Forward side buttons, for every app.
-- The Logitech M650 sends BTN_BACK (mouse:278) / BTN_FORWARD (mouse:277) and no
-- scancode, so it can't be remapped with udev/hwdb, and most apps (Qt, Zen's back)
-- ignore those buttons. Turn them into the universal Alt+Left / Alt+Right for the
-- focused window instead. Terminals are skipped: there Alt+arrows jump words.
local nav_skip = { ["kitty"] = true, ["kitty-scratch"] = true, ["kitty-btop"] = true, ["com.mitchellh.ghostty"] = true, ["org.wezfurlong.wezterm"] = true }
-- send_shortcut leaves the app thinking Num Lock is off (desk/actions/relock.sh puts it back)
local function shortcut(opts)
    hl.dispatch(hl.dsp.send_shortcut(opts))
    hl.dispatch(hl.dsp.exec_cmd("~/.local/bin/desk relock"))
end
local function nav(dir)
    return function()
        local w = hl.get_active_window()
        if w and not nav_skip[w.class] then
            shortcut({ mods = "ALT", key = dir, window = "address:" .. w.address })
        end
    end
end
hl.bind("mouse:278", nav("Left"),  { description = "Back (Alt+Left)" })
hl.bind("mouse:277", nav("Right"), { description = "Forward (Alt+Right)" })

-- Ctrl+Q quits a whole app (every Zen / Windsurf / Claude window), so ask first when it has more than one, with an option to close only this window (desk quit-app).
-- Ctrl+Shift+Q quits straight away. Terminals keep both keys for themselves (same list as above).
local function quit(ask)
    return function()
        local w = hl.get_active_window()
        if not w then return end
        local to = "address:" .. w.address
        if nav_skip[w.class] then
            shortcut({ mods = ask and "CTRL" or "CTRL SHIFT", key = "Q", window = to })
        elseif ask then
            hl.dispatch(hl.dsp.exec_cmd("~/.local/bin/desk quit-app " .. w.address))
        else
            shortcut({ mods = "CTRL", key = "Q", window = to })
        end
    end
end
hl.bind("CTRL + Q",         quit(true),  { description = "Quit the app (asks first if it has several windows)" })
hl.bind("CTRL + SHIFT + Q", quit(false), { description = "Quit the app now" })

-- Hex dictation (hex-bin). Hex registers these via the GlobalShortcuts portal;
-- Hyprland only fires them when bound here. `global` forwards press AND release,
-- so Hex's hold-to-talk and double-tap-to-lock both work.
hl.bind(key("D"),         hl.dsp.global("anomaly.hex:dictation"),  { description = "Dictate (hold)" })      -- not Alt: a lone Alt tap focuses Electron/Firefox menu bars and eats the paste
hl.bind(key("SHIFT + D"), hl.dsp.global("anomaly.hex:paste-last"), { description = "Paste last dictation" })

-- Caps Lock / Num Lock pop-ups come from swayosd-libinput-backend (system service), no binds needed

-- ---------------------------------------------------------------------------------------------
-- Windows the binds open
-- ---------------------------------------------------------------------------------------------
-- same frame as rofi: faint 1px outline, 18px corners
local frame = { border_size = 1, border_color = "rgba(ffffff33)", rounding = 18 }
local function popup_window(class, size)
    local r = { match = { class = class }, float = true, size = size, center = true }
    for k, v in pairs(frame) do r[k] = v end
    hl.window_rule(r)
end
-- (Super+V clipboard, Super+A Ask Claude, Super+W wallpapers and Super+/ keyboard are cards now,
--  like Spotlight: desk/lib/theme_css.LayerCard. The cat's settings is a window you work in for a while)
popup_window("^dev\\.ameyo\\.ManulSettings$",    "920 620") -- Pallas cat settings (right-click the cat)
popup_window("^spotlight-shell$",                "1000 600") -- Spotlight's "!": a command in a terminal
