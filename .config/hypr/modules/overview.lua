-- Workspace overview (Super+Ctrl+Up): the Hyprspace plugin (github.com/KZDKM/Hyprspace).
-- A strip of every workspace with live window previews.
--   Keyboard (only while it's open): ←/→ previous / next tile, 1-9 / 0 jump to a workspace,
--   Shift+←/→ take the focused window along, Enter / Esc / Super+Ctrl+Up close it.
--   Mouse: click a workspace to go there, drag a window onto another workspace to move it.
-- Hyprspace has no keys of its own, so the keys are a Hyprland submap entered when it opens.
-- The plugin doesn't say when it closes, so it only closes from these keys (clicks and the
-- plugin's own Esc/gestures are turned off below); otherwise the submap could get stuck on.
--
-- Install once (needs sudo for /var/cache/hyprpm):
--   sudo pacman -S --needed hyprpm cmake meson cpio pkgconf
--   hyprpm update && hyprpm add https://github.com/KZDKM/Hyprspace && hyprpm enable Hyprspace
-- After a Hyprland update, run `hyprpm update` to rebuild it (Hyprland refuses an outdated plugin).
--
-- Until the plugin is loaded, everything here is skipped and the key shows a hint instead.

local function loaded()
    return hl.plugin ~= nil and hl.plugin.overview ~= nil
end

-- Load the plugins hyprpm has enabled, then re-read this config so the settings below apply
-- (the plugin's options only exist once it's loaded).
hl.on("hyprland.start", function()
    hl.exec_cmd("sh -c 'command -v hyprpm >/dev/null && hyprpm reload -n && hyprctl reload'")
end)

if loaded() then
    -- Window-border tint from the wallpaper (desk/theme/theme-border.py), white if it's missing
    local ok, c = pcall(dofile, os.getenv("HOME") .. "/.cache/wal/colors-hyprland.lua")
    local accent = (ok and type(c) == "table" and c.active_border) or "rgba(ffffffb2)"

    hl.config({
        plugin = {
            overview = {
                -- glass panel like the rest of the desktop (blurred by Hyprland)
                panelColor                  = "rgba(12121699)",
                panelBorderColor            = "rgba(ffffff14)",
                panelBorderWidth            = 1,
                panelHeight                 = 210,  -- the largest; fit() shrinks it so every tile fits
                reservedArea                = 44,   -- start below the bar (waybar: 10 margin + 28 high)
                workspaceMargin             = 14,
                centerAligned               = true,
                workspaceBorderSize         = 2,
                workspaceActiveBorder       = accent,
                workspaceInactiveBorder     = "rgba(ffffff1a)",
                workspaceActiveBackground   = "rgba(ffffff12)",
                workspaceInactiveBackground = "rgba(ffffff08)",
                dragAlpha                   = 0.7,
                disableBlur                 = false,

                -- behaviour
                autoDrag             = true,   -- click-and-drag moves windows without a modifier
                autoScroll           = true,   -- scroll over the windows to change workspace
                exitOnClick          = false,  -- closing is left to the keys (see the top of this file)
                exitOnSwitch         = false,
                exitKey              = "",     -- Esc is the submap's, so the submap is always left too
                disableGestures      = true,   -- a swipe could close it behind the submap's back
                switchOnDrop         = true,   -- follow a window you drop on another workspace
                showNewWorkspace     = true,   -- an empty slot at the end: drop a window there for a new workspace
                showEmptyWorkspace   = false,  -- only real workspaces, so the strip matches the arrow keys
                showSpecialWorkspace = false,  -- keeps stashed windows (Super+H) and the drop-down terminal out
            },
        },
    })
end

local function is_open()
    return hl.get_current_submap() == "overview"
end

-- The strip's tiles: every numbered workspace that exists, then the "new workspace" slot.
-- The plugin can't scroll to follow the keyboard, so the strip is sized to fit them all instead.
local MAX_HEIGHT, MIN_HEIGHT, MARGIN, SIDE = 210, 90, 14, 40

local function tiles()
    local ids, have = {}, {}
    for _, w in ipairs(hl.get_workspaces()) do
        if w.id and w.id > 0 then ids[#ids + 1] = w.id; have[w.id] = true end
    end
    table.sort(ids)
    local new = (ids[#ids] or 0) + 1
    while have[new] do new = new + 1 end
    ids[#ids + 1] = new
    return ids
end

-- Height that fits n tiles across the monitor: each tile is (height - 2 margins) tall, monitor-shaped.
local function fit(n)
    local m = hl.get_monitor_at_cursor()
    if not m or not m.width or m.width == 0 then return end
    local W, H = m.width / (m.scale or 1), m.height / (m.scale or 1)
    local h = (W - 2 * SIDE - (n + 1) * MARGIN) / n * H / W + 2 * MARGIN
    h = math.floor(math.max(MIN_HEIGHT, math.min(MAX_HEIGHT, h)))
    hl.config({ plugin = { overview = { panelHeight = h } } })
end

-- Step to the previous / next tile (no wrap-around); with `carry`, take the focused window along.
local function step(dir, carry)
    return function()
        local ids, cur = tiles(), hl.get_active_workspace()
        local at = 1
        for i, id in ipairs(ids) do if cur and id == cur.id then at = i end end
        local target = ids[math.max(1, math.min(#ids, at + dir))]
        if not cur or target == cur.id then return end
        -- going to the "new" slot adds a tile; leaving an empty workspace removes one
        local n = #ids + ((target == ids[#ids]) and 1 or 0) - ((cur.is_empty and not carry) and 1 or 0)
        if carry and #cur:get_windows() <= 1 then n = n - 1 end
        fit(math.max(1, n))
        if carry then
            hl.dispatch(hl.dsp.window.move({ workspace = target }))
        else
            hl.dispatch(hl.dsp.focus({ workspace = target }))
        end
    end
end

local function close()
    hl.dispatch(hl.dsp.submap("reset"))
    if loaded() then hl.plugin.overview.close() end
end

-- Keys while the overview is open. Keys not listed here still reach the focused app.
hl.define_submap("overview", function()
    hl.bind("left",          step(-1))
    hl.bind("right",         step(1))
    hl.bind("SHIFT + left",  step(-1, true))
    hl.bind("SHIFT + right", step(1, true))
    for i = 1, 10 do
        hl.bind(tostring(i % 10), function()
            local ids = tiles()
            local exists = false
            for k = 1, #ids - 1 do if ids[k] == i then exists = true end end
            fit(#ids + (exists and 0 or 1))
            hl.dispatch(hl.dsp.focus({ workspace = i }))
        end)
    end
    hl.bind("RETURN",            close)
    hl.bind("KP_Enter",          close)
    hl.bind("Escape",            close)
    hl.bind("SUPER + CTRL + up", close)
end)

-- Super+Ctrl+Up (bound in binds.lua, with a description, so the cheat sheet lists it)
local M = {}
function M.toggle()
    if loaded() then
        if is_open() then
            close()
        else
            fit(#tiles())
            hl.plugin.overview.open()
            hl.dispatch(hl.dsp.submap("overview"))
        end
    else
        hl.notification.create({
            text = "Workspace overview needs the Hyprspace plugin: see ~/.config/hypr/modules/overview.lua",
            timeout = 6000,
        })
    end
end
return M
