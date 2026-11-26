set -g fish_greeting   # no "Welcome to fish" message

if status is-interactive
    # Commands to run in interactive sessions can go here
    zoxide init fish | source
    starship init fish | source
    fzf --fish | source

    if set -q SSH_CONNECTION
        set -gx EDITOR nvim
    end
end
