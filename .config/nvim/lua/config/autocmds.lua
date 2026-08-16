-- Autocmds are automatically loaded on the VeryLazy event
-- Default autocmds that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/autocmds.lua
--
-- Add any additional autocmds here
-- with `vim.api.nvim_create_autocmd`
--
-- Or remove existing autocmds by their group name (which is prefixed with `lazyvim_` for the defaults)
-- e.g. vim.api.nvim_del_augroup_by_name("lazyvim_wrap_spell")

vim.api.nvim_create_autocmd("FileType", {
  pattern = "spectre_panel",
  callback = function()
    vim.keymap.set("n", "R", "<cmd>lua require('spectre.actions').replace_all()<CR>", { buffer = true })
  end,
})

vim.api.nvim_create_autocmd("VimEnter", {
  callback = function()
    local wal = vim.fn.expand("~/.cache/wal/colors-wal.vim")
    if vim.fn.filereadable(wal) == 1 then
      vim.cmd("silent source " .. wal)
    end
  end,
})
