-- Command palette (Spotlight's ">" actions, ~/.config/rofi/scripts/palette.py): every keybind plus
-- toggles and actions that have no key, searchable by name.
--
-- So the palette can run a keybind exactly as pressing it would (dispatchers and Lua functions
-- included, not only commands), hl.bind is wrapped here to remember each bind's action by its
-- key. The palette then runs:  hyprctl dispatch 'require("modules.palette").run("SUPER + v")'
-- Keys are matched in one spelling (canon below; rofi/scripts/binds.py writes the same), so
-- "SHIFT + SUPER + V" and "SUPER + SHIFT + v" are the same bind.
-- Binds inside submaps (e.g. the overview's arrow keys) are left out.
-- Must be required before modules.binds.

local M = { actions = {} }

local MODS = { "SUPER", "CTRL", "ALT", "SHIFT" }
local ALIASES = { CONTROL = "CTRL", WIN = "SUPER", LOGO = "SUPER", MOD4 = "SUPER", META = "SUPER", MOD1 = "ALT" }

-- "SHIFT + super + V" -> "SUPER + SHIFT + v"
function M.canon(keys)
    local have, key = {}, ""
    for part in tostring(keys):gmatch("[^+]+") do
        local p = part:match("^%s*(.-)%s*$")
        local u = p:upper()
        u = ALIASES[u] or u
        if u == "SUPER" or u == "CTRL" or u == "ALT" or u == "SHIFT" then
            have[u] = true
        elseif p ~= "" then
            key = p
        end
    end
    local out = {}
    for _, m in ipairs(MODS) do
        if have[m] then out[#out + 1] = m end
    end
    out[#out + 1] = key:lower()
    return table.concat(out, " + ")
end

local bind, define_submap = hl.bind, hl.define_submap
local depth = 0 -- > 0 while a submap's binds are being defined

hl.bind = function(keys, action, ...)
    if depth == 0 and type(keys) == "string" then
        local opts = ...
        if not (type(opts) == "table" and opts.release) then -- the press, not a hold-to-talk release
            M.actions[M.canon(keys)] = action
        end
    end
    return bind(keys, action, ...)
end

hl.define_submap = function(name, ...)
    local args = table.pack(...)
    for i = 1, args.n do
        local fn = args[i]
        if type(fn) == "function" then
            args[i] = function(...)
                depth = depth + 1
                local r = table.pack(pcall(fn, ...))
                depth = depth - 1
                if not r[1] then error(r[2], 0) end
                return table.unpack(r, 2, r.n)
            end
        end
    end
    return define_submap(name, table.unpack(args, 1, args.n))
end

-- short on-screen message: the dynamic island if it runs, else swayosd, else a notification
local function popup(msg, icon)
    hl.exec_cmd(string.format("~/.config/hypr/scripts/osd.py message \"%s\" %s", msg, icon))
end

-- The keybind's own action (a dispatcher or a function), for hl.dispatch.
function M.run(keys)
    return M.actions[M.canon(keys)] or function()
        popup("No keybind " .. keys, "dialog-warning-symbolic")
    end
end

-- Look toggles for the palette. They last until Hyprland reloads its config.
local saved_gaps
local toggles = {
    animations = function()
        local on = not hl.get_config("animations.enabled")
        hl.config({ animations = { enabled = on } })
        return "Animations", on
    end,
    blur = function()
        local on = not hl.get_config("decoration.blur.enabled")
        hl.config({ decoration = { blur = { enabled = on } } })
        return "Blur", on
    end,
    gaps = function()
        local out = hl.get_config("general.gaps_out")
        local on = (type(out) == "table" and out.top or out or 0) == 0
        if on then
            local g = saved_gaps or { gaps_in = 4, gaps_out = 10 }
            hl.config({ general = { gaps_in = g.gaps_in, gaps_out = g.gaps_out } })
        else
            local gin = hl.get_config("general.gaps_in")
            saved_gaps = { gaps_in = type(gin) == "table" and gin.top or gin, gaps_out = out.top or out }
            hl.config({ general = { gaps_in = 0, gaps_out = 0 } })
        end
        return "Gaps", on
    end,
    dim = function()
        local on = not hl.get_config("decoration.dim_inactive")
        hl.config({ decoration = { dim_inactive = on, dim_strength = 0.12 } })
        return "Dim other windows", on
    end,
}

function M.toggle(name)
    return function()
        local t = toggles[name]
        if not t then return end
        local label, on = t()
        popup(label .. " · " .. (on and "On" or "Off"), on and "object-select-symbolic" or "window-close-symbolic")
    end
end

return M
