--- @since 26.8.15
-- The git branch of the folder you're in, quietly on the right of the status line; nothing
-- outside a repo. Refreshed on every cd and tab switch, off the UI thread.
-- Style: [githead] style = { ... } in theme.toml (plugin styles are ignored in a flavor).

local current = ya.sync(function() return tostring(cx.active.current.cwd) end)

local save = ya.sync(function(st, dir, branch)
	if tostring(cx.active.current.cwd) ~= dir then return end -- moved on while git ran
	if st.branch ~= branch then
		st.branch = branch
		ui.render()
	end
end)

local function setup(st)
	local refresh = function() ya.emit("plugin", { "githead" }) end
	ps.sub("cd", refresh)
	ps.sub("tab", refresh)

	Status:children_add(function()
		if not st.branch or st.branch == "" then return ui.Line("") end
		local style = (th.githead and th.githead.style) or ui.Style():fg("darkgray")
		return ui.Line { ui.Span("\u{e725} " .. st.branch .. "  "):style(style) }
	end, 500, Status.RIGHT)
end

local function entry()
	local dir = current()
	local out = Command("git")
		:arg({ "-C", dir, "symbolic-ref", "--short", "-q", "HEAD" })
		:stdout(Command.PIPED)
		:stderr(Command.NULL)
		:output()
	local branch = (out and out.status.success) and out.stdout:gsub("%s+$", "") or ""
	save(dir, branch)
end

return { setup = setup, entry = entry }
