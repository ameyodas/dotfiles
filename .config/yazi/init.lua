-- Yazi plugins (installed from package.toml by `ya pkg install`; githead is this repo's own)

require("full-border"):setup { set = "rounded" }   -- one thin rounded frame round the panes
require("git"):setup { order = 1500 }               -- git status dot in the file list
require("githead"):setup()                          -- git branch on the right of the status line
require("smart-enter"):setup { open_multi = true }

require("bookmarks"):setup {
	persist = "all",
	desc_format = "parent",
	file_pick_mode = "parent",
	notify = {
		enable = true,
		timeout = 1.5,
		message = {
			new = "Bookmarked <folder> as <key>",
			delete = "Removed bookmark <key>",
			delete_all = "Removed all bookmarks",
		},
	},
}
