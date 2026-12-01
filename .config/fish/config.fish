set -g fish_greeting   # no "Welcome to fish" message

# extra bin folders (fish_add_path skips any this machine doesn't have)
fish_add_path -g ~/.local/bin ~/.opencode/bin ~/.bun/bin ~/flutter/bin

if status is-interactive
    # Commands to run in interactive sessions can go here
    zoxide init fish | source
    starship init fish | source
    fzf --fish | source

    if set -q SSH_CONNECTION
        set -gx EDITOR nvim
    end
end
