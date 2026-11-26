-- exec-once: run only when Hyprland starts
hl.on("hyprland.start", function()
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")
    hl.exec_cmd("hyprctl setcursor GoogleDot-Black 22")
    -- config.reloaded fires before the Wayland socket is up on boot, so swaybg
    -- launched from there dies; set the wallpaper again once Hyprland is ready.
    hl.exec_cmd("walset")
end)

-- exec: run on every config load (config.reloaded also fires on the initial load)
local function on_every_load()
    hl.exec_cmd("walset")
    -- snappy-switcher (Alt+Tab) runs as its systemd user service; starting it here
    -- spawned one more daemon on every config reload.
end
hl.on("config.reloaded", on_every_load)
