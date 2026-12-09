-- exec-once: run only when Hyprland starts
hl.on("hyprland.start", function()
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")
    hl.exec_cmd("hyprctl setcursor GoogleDot-Black 22")
    -- the design values every menu reads (rofi imports ~/.cache/theme/rofi.rasi): made fresh at
    -- login, in case the cache was cleared; walset remakes them on every wallpaper change
    hl.exec_cmd("~/.config/hypr/scripts/wal-theme.py")
    -- the wallpaper (swaybg), once Hyprland is ready: only here, not on every config load,
    -- where it ran twice at login and restarted swaybg on every `hyprctl reload` (walset itself
    -- reloads after a wallpaper change). swaybg keeps running across reloads on its own.
    hl.exec_cmd("walset")
    -- login sound (system sounds; hypr/scripts/sound.sh), once the audio server is up
    hl.exec_cmd("sh -c 'sleep 2; ~/.config/hypr/scripts/sound.sh login'")
end)

-- Nothing runs on every config load (config.reloaded): walset moved to the start above, and
-- snappy-switcher (Alt+Tab) runs as its systemd user service (starting it on each load spawned
-- one more daemon every reload).
