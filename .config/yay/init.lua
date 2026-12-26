-- yay 13's own config (doc: github.com/Jguer/yay/blob/next/doc/lua.md).
-- pacman and makepkg run behind `desk pac-view`, the clean screen fish's `pacman` uses too: a short
-- plan, one question, one progress line. PAC_PLAIN=1 yay … shows everything as usual.

local HOME = os.getenv("HOME")
local BIN = (os.getenv("XDG_CONFIG_HOME") or HOME .. "/.config") .. "/yay/bin/"
local desk = io.open(HOME .. "/.local/bin/desk")          -- not linked yet (halfway through setup.sh): plain yay
local PLAIN = not desk or (os.getenv("PAC_PLAIN") or "") ~= ""
if desk then desk:close() end

if not PLAIN then
  yay.opt.sudo_bin = BIN .. "sudo"
  yay.opt.makepkg_bin = BIN .. "makepkg"
end

-- fewer questions; the review of AUR packages is below
yay.opt.clean_menu = false
yay.opt.diff_menu = PLAIN
yay.opt.remove_make = "yes"      -- packages only needed for building go again afterwards
yay.opt.clean_after = true       -- and so do the sources and the built package

-- ── updates: one short plan instead of the numbered list ──────────────────
-- e at the question opens yay's own menu, to leave packages out
yay.create_autocmd("UpgradeSelect", {
  desc = "the update plan",
  callback = function(event)
    if PLAIN then return end
    local path = os.tmpname()
    local f = assert(io.open(path, "w"))
    for _, list in ipairs({ event.data.upgrades, event.data.pulled_dependencies }) do
      for _, p in ipairs(list) do
        f:write(table.concat({ p.name, p.repository, p.local_version, p.remote_version }, "\t"), "\n")
      end
    end
    f:close()
    os.setenv("PAC_CONF", yay.opt.pacman_conf or "/etc/pacman.conf")
    os.execute(HOME .. "/.local/bin/desk pac-view plan " .. path)
    f = assert(io.open(path))
    local answer = f:read("*a")
    f:close()
    os.remove(path)
    if answer == "no" then yay.abort("Nothing changed.") end
    if answer ~= "yes" then return end         -- "exclude", or no answer came back: yay's own menu
    os.setenv("PAC_CONFIRMED", "1")            -- pacman's "Proceed?" is answered; its other questions aren't
    return { exclude = {}, skip_menu = true }
  end,
})

-- ── AUR packages: what's new in the build files, always shown before building ──
-- (yay's own version is a menu and a raw diff). No clear yes, or it can't be shown: nothing is built
yay.create_autocmd("AURPreInstall", {
  desc = "the AUR review",
  callback = function(event)
    if PLAIN then return end
    local path = os.tmpname()
    local dir = "'" .. event.data.dir:gsub("'", "'\\''") .. "'"
    os.execute(HOME .. "/.local/bin/desk pac-view review " .. path .. " " .. dir)
    local f = assert(io.open(path))
    local answer = f:read("*a")
    f:close()
    os.remove(path)
    if answer ~= "yes" then yay.abort("not approved, so nothing was built.") end
    os.setenv("PAC_CONFIRMED_AUR", "1")        -- that was the question: pacman's isn't asked after the build
  end,
})

-- ── search results: name, version and what matters, then the description ──
local ESC = string.char(27)
local function sgr(code, s) return ESC .. "[" .. code .. "m" .. s .. ESC .. "[0m" end
local function bold(s) return sgr("1", s) end
local function dim(s) return sgr("2", s) end

local function row(repo, d, facts)
  local line = bold(d.name) .. " " .. sgr("32", d.version) .. "  " .. dim(repo)
  if d.local_version ~= "" then
    line = line .. "  " .. sgr("36", d.local_version == d.version and "installed" or "installed " .. d.local_version)
  end
  for _, f in ipairs(facts) do line = line .. "  " .. f end
  return line .. "\n    " .. dim(d.description)
end

yay.create_autocmd("RenderSync", {
  desc = "repo search results",
  callback = function(event) return row(event.data.repository, event.data, {}) end,
})

yay.create_autocmd("RenderAUR", {
  desc = "AUR search results: votes, and only the warnings that apply",
  callback = function(event)
    local d, facts = event.data, {}
    facts[1] = dim(d.votes .. (d.votes == 1 and " vote" or " votes"))
    if d.out_of_date ~= 0 then facts[#facts + 1] = sgr("33", "out of date") end
    if d.maintainer == "" then facts[#facts + 1] = sgr("33", "no maintainer") end
    if os.time() - d.first_submitted < 30 * 86400 then facts[#facts + 1] = sgr("33", "new this month") end
    return row("aur", d, facts)
  end,
})
