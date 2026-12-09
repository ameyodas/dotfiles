hl.config({ animations = { enabled = true } })

hl.curve("myBezier", { type = "bezier", points = { {0.05, 0.9}, {0.1, 1.05} } })

hl.animation({ leaf = "windows",     enabled = true, speed = 7,  bezier = "myBezier" })
hl.animation({ leaf = "windowsIn",   enabled = true, speed = 7,  bezier = "myBezier", style = "slide" })
hl.animation({ leaf = "windowsOut",  enabled = true, speed = 7,  bezier = "myBezier", style = "slide" })
hl.animation({ leaf = "border",      enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "borderangle", enabled = true, speed = 8,  bezier = "default" })
hl.animation({ leaf = "fade",        enabled = true, speed = 7,  bezier = "default" })
hl.animation({ leaf = "workspaces",  enabled = true, speed = 6,  bezier = "myBezier", style = "slide" })

-- Menus, cards and panels (layers): one motion for all of them. In: rises and settles with a
-- small bounce ("rise", ~0.25 s); out: drops away, picking up speed ("drop", ~0.2 s). Speed is in
-- tenths of a second. What moves where is set per kind in decoration.lua: cards and menus come up
-- from the bottom, edge panels (notifications, shelf) from their edge. The fade keeps pace.
hl.curve("rise", { type = "bezier", points = { {0.22, 1}, {0.36, 1.02} } })   -- spreads the move over the frames (smooth), a light settle at the end
hl.curve("drop", { type = "bezier", points = { {0.5, 0}, {0.75, 0} } })
hl.animation({ leaf = "layersIn",      enabled = true, speed = 2.5, bezier = "rise", style = "slide" })
hl.animation({ leaf = "layersOut",     enabled = true, speed = 2.1, bezier = "drop", style = "slide" })
hl.animation({ leaf = "fadeLayersIn",  enabled = true, speed = 2, bezier = "rise" })
hl.animation({ leaf = "fadeLayersOut", enabled = true, speed = 2.1, bezier = "drop" })

-- drop-downs (Super+` terminal, Super+Shift+Esc btop): slide down from the top with a fade.
-- Special workspaces always enter from the bottom with "slidevert"; a negative distance flips it.
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 5, bezier = "myBezier", style = "slidefadevert -50%" })
