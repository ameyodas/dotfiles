-- Neovim's colours follow the wallpaper. This is tokyonight (it styles every LazyVim plugin)
-- with a "wal" style whose palette comes from pywal's ~/.cache/wal/colors.json. Muted wallpaper
-- colours are lifted to a readable lightness/saturation; their hues stay the wallpaper's.
-- Open Neovims recolour themselves when walset (Super+W) writes a new palette.
-- No palette yet (pywal not run)? It falls back to tokyonight's own "night" colours.

local WAL = vim.fn.expand("~/.cache/wal/colors.json")

-- ---- small colour helpers ----
local function rgb(hex)
  hex = hex:gsub("#", "")
  return tonumber(hex:sub(1, 2), 16) / 255, tonumber(hex:sub(3, 4), 16) / 255, tonumber(hex:sub(5, 6), 16) / 255
end

local function hex(r, g, b)
  local function c(x) return math.floor(math.max(0, math.min(1, x)) * 255 + 0.5) end
  return string.format("#%02x%02x%02x", c(r), c(g), c(b))
end

local function to_hsl(r, g, b)
  local mx, mn = math.max(r, g, b), math.min(r, g, b)
  local l = (mx + mn) / 2
  if mx == mn then return 0, 0, l end
  local d = mx - mn
  local s = l > 0.5 and d / (2 - mx - mn) or d / (mx + mn)
  local h
  if mx == r then h = (g - b) / d + (g < b and 6 or 0)
  elseif mx == g then h = (b - r) / d + 2
  else h = (r - g) / d + 4 end
  return h / 6, s, l
end

local function from_hsl(h, s, l)
  if s == 0 then return l, l, l end
  local function f(p, q, t)
    t = t % 1
    if t < 1 / 6 then return p + (q - p) * 6 * t end
    if t < 1 / 2 then return q end
    if t < 2 / 3 then return p + (q - p) * (2 / 3 - t) * 6 end
    return p
  end
  local q = l < 0.5 and l * (1 + s) or l + s - l * s
  local p = 2 * l - q
  return f(p, q, h + 1 / 3), f(p, q, h), f(p, q, h - 1 / 3)
end

-- same hue, lightness and saturation pulled into a readable range for text on a dark background
local function tune(c, l, smin, smax)
  local h, s, _ = to_hsl(rgb(c))
  return hex(from_hsl(h, math.max(smin or 0.30, math.min(smax or 0.65, s)), l or 0.70))
end

-- a + (b - a) * t
local function mix(a, b, t)
  local ar, ag, ab = rgb(a)
  local br, bg, bb = rgb(b)
  return hex(ar + (br - ar) * t, ag + (bg - ag) * t, ab + (bb - ab) * t)
end

local function read_wal()
  local ok, data = pcall(function() return vim.json.decode(table.concat(vim.fn.readfile(WAL), "\n")) end)
  if ok and type(data) == "table" and data.colors and data.special then return data end
end

-- tokyonight palette built from the wallpaper (same keys as tokyonight.colors.storm)
local function wal_palette()
  local w = read_wal()
  if not w then return vim.deepcopy(require("tokyonight.colors.night")) end
  local c, bg, fg = w.colors, w.special.background, w.special.foreground
  local red, green, yellow = tune(c.color1), tune(c.color2), tune(c.color3)
  local blue, magenta, cyan = tune(c.color4), tune(c.color5), tune(c.color6)
  return {
    bg = bg,
    bg_dark = mix(bg, "#000000", 0.25),
    bg_dark1 = mix(bg, "#000000", 0.4),
    bg_highlight = mix(bg, fg, 0.08),
    fg = fg,
    fg_dark = mix(fg, bg, 0.15),
    fg_gutter = mix(bg, fg, 0.22),
    comment = tune(c.color8, 0.55, 0.05, 0.25),
    dark3 = mix(bg, fg, 0.35),
    dark5 = mix(bg, fg, 0.5),
    terminal_black = mix(bg, fg, 0.3),
    red = red,
    red1 = tune(c.color1, 0.60, 0.45, 0.75),
    orange = tune(c.color3, 0.72, 0.40),
    yellow = yellow,
    green = green,
    green1 = tune(c.color6, 0.74),
    green2 = tune(c.color2, 0.55),
    teal = tune(c.color6, 0.62),
    blue = blue,
    blue0 = mix(bg, blue, 0.35),   -- search / selection background
    blue1 = tune(c.color4, 0.76),
    blue2 = tune(c.color6, 0.66),
    blue5 = tune(c.color4, 0.80),
    blue6 = tune(c.color6, 0.85),
    blue7 = mix(bg, blue, 0.25),
    cyan = cyan,
    magenta = magenta,
    magenta2 = tune(c.color5, 0.62, 0.50, 0.80),
    purple = tune(c.color5, 0.64),
    git = { add = green, change = blue, delete = red },
  }
end

-- recolour open Neovims when walset writes a new palette (debounced: pywal writes many files)
local watcher, timer
local function watch()
  if watcher then return end
  watcher, timer = vim.uv.new_fs_event(), vim.uv.new_timer()
  if not watcher or not timer then return end
  watcher:start(vim.fn.fnamemodify(WAL, ":h"), {}, function(_, name)
    if name ~= "colors.json" then return end
    timer:stop()
    timer:start(300, 0, vim.schedule_wrap(function()
      if (vim.g.colors_name or ""):find("^tokyonight") then vim.cmd.colorscheme("tokyonight") end
    end))
  end)
end

return {
  {
    "folke/tokyonight.nvim",
    opts = function(_, opts)
      -- a custom style: tokyonight derives selection, diff, border colours etc. from this palette
      require("tokyonight.colors").styles.wal = function() return wal_palette() end
      watch()
      return vim.tbl_deep_extend("force", opts, {
        style = "wal",
        cache = false,   -- the palette changes with the wallpaper
        transparent = true,   -- kitty's translucent, wal-coloured background shows through
        styles = { sidebars = "transparent", floats = "transparent" },
      })
    end,
  },
  { "LazyVim/LazyVim", opts = { colorscheme = "tokyonight" } },
}
