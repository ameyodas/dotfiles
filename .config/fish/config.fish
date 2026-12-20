set -g fish_greeting   # no "Welcome to fish" message

# extra bin folders (fish_add_path skips any this machine doesn't have)
fish_add_path -g ~/.local/bin ~/.opencode/bin ~/.bun/bin ~/flutter/bin

# lazygit: its config plus the wallpaper colours desk/theme/theme-lazy.py writes
set -gx LG_CONFIG_FILE ~/.config/lazygit/config.yml,~/.cache/theme/lazygit.yml

# fzf, bat and man pages in the terminal's own 16 colours, which kitty takes from the wallpaper
# (like tmux): nothing to regenerate when the wallpaper changes. The current line in fzf is bright
# and bold rather than filled, matches use the accent (colour 4), the rest is dimmed (colour 8);
# the gutter is blank (newer fzf draws it as a solid ▌ block in the text colour).
set -gx FZF_DEFAULT_OPTS "--gutter=' ' --color=16,fg:7,fg+:15:bold,bg:-1,bg+:-1,gutter:-1,hl:4:bold,hl+:4:bold,query:15,prompt:4,pointer:4,marker:4,info:8,spinner:8,header:8,border:8,separator:8,scrollbar:8,label:8"
set -gx BAT_THEME ansi
set -gx MANPAGER "sh -c 'col -bx | bat -l man -p'"   # man pages coloured by bat
set -gx MANROFFOPT -c

if status is-interactive
    # Commands to run in interactive sessions can go here
    zoxide init fish | source
    starship init fish | source
    fzf --fish | source

    if set -q SSH_CONNECTION
        set -gx EDITOR nvim
    end
end
