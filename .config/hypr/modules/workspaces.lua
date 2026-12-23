-- Which app opens on which workspace. One line per app: place(class, workspace, follow).
--   class  : the window's class as a regex (`hyprctl clients` shows it while the app is open)
--   follow : true  = opening the app also takes you to its workspace
--            false = it opens there quietly and you stay where you are
-- Only affects windows as they open; Hyprland reloads this file when you save it.

local function place(class, ws, follow)
    hl.window_rule({
        name      = "workspace-" .. ws .. "-" .. class:gsub("[^%w]", ""),
        match     = { class = class },
        workspace = follow and tostring(ws) or (ws .. " silent"),
    })
end

-- Flatpak apps report their app ID as the class (app.zen_browser.zen, not zen), so each line takes both.
place("^(limusic|limusic-app|Limusic)$",                        10, true)  -- music (Super+M)
place("^(discord|Discord|com\\.discordapp\\.Discord)$",          9, true)
place("^(slack|Slack|com\\.slack\\.Slack)$",                      8, true)
place("^(zen|zen-browser|zen-alpha|app\\.zen_browser\\.zen)$",    7, true)  -- Zen (Super+Z)
place("^(firefox|Firefox|org\\.mozilla\\.firefox)$",              6, true)
place("^com\\.anthropic\\.Claude$",                               2, true)  -- Claude desktop
