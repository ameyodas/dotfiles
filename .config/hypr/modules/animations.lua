hl.config({ animations = { enabled = true } })

-- One motion language, no bounce. Speed is in tenths of a second.
--   arrive: things appearing. A quick lift, then a long, soft landing (Material 3 "emphasized decelerate").
--           Most of the travel happens early, so it feels alive, but it never goes past the end.
--   glide:  things moving or resizing in place. Starts softly, lands calmly (Material 3 "standard").
--   leave:  things going away. Picks up speed as it goes (Material 3 "emphasized accelerate").
-- Opening 300 ms, closing 200 ms: an exit is about two thirds of its entry, so the eye isn't kept waiting.
-- Earlier sets are kept next to this file as animations.<date>*.lua.bak (gitignored).
hl.curve("arrive", { type = "bezier", points = { {0.05, 0.7}, {0.1, 1} } })
hl.curve("glide", { type = "bezier", points = { {0.2, 0}, {0, 1} } })
hl.curve("leave", { type = "bezier", points = { {0.3, 0}, {0.8, 0.15} } })

-- Windows: slide in from the nearest edge, slide back out the same way
hl.animation({ leaf = "windows",     enabled = true, speed = 3, bezier = "glide" })
hl.animation({ leaf = "windowsIn",   enabled = true, speed = 3, bezier = "arrive", style = "slide" })
hl.animation({ leaf = "windowsOut",  enabled = true, speed = 2, bezier = "leave", style = "slide" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 3, bezier = "glide" })
hl.animation({ leaf = "fade",        enabled = true, speed = 3, bezier = "glide" })
hl.animation({ leaf = "fadeIn",      enabled = true, speed = 3, bezier = "arrive" })
hl.animation({ leaf = "fadeOut",     enabled = true, speed = 2, bezier = "leave" })
hl.animation({ leaf = "border",      enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "borderangle", enabled = true, speed = 8,  bezier = "default" })
hl.animation({ leaf = "workspaces",  enabled = true, speed = 3, bezier = "arrive", style = "slide" })

-- Menus, cards and panels (layers): arrive and leave, like windows. What moves where is set per kind in
-- decoration.lua: cards and menus come up from the bottom, edge panels (notifications, shelf) from their edge.
hl.animation({ leaf = "layersIn",      enabled = true, speed = 3, bezier = "arrive", style = "slide" })
hl.animation({ leaf = "layersOut",     enabled = true, speed = 2, bezier = "leave", style = "slide" })
hl.animation({ leaf = "fadeLayersIn",  enabled = true, speed = 3, bezier = "arrive" })
hl.animation({ leaf = "fadeLayersOut", enabled = true, speed = 2, bezier = "leave" })

-- drop-downs (Super+` terminal, Super+Shift+Esc btop): slide down from the top with a fade.
-- Special workspaces always enter from the bottom with "slidevert"; a negative distance flips it.
hl.animation({ leaf = "specialWorkspace",    enabled = true, speed = 3, bezier = "arrive", style = "slidefadevert -50%" })
hl.animation({ leaf = "specialWorkspaceOut", enabled = true, speed = 2, bezier = "leave", style = "slidefadevert -50%" })
