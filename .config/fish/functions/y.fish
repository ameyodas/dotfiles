# y: Yazi, and when you quit (q) the shell is in the folder you were in. Q quits without moving.
function y --wraps yazi --description 'Yazi; the shell follows to the folder you quit in'
    set -l tmp (mktemp -t yazi-cwd.XXXXXX)
    command yazi $argv --cwd-file="$tmp"
    if read -z cwd <"$tmp"; and [ -n "$cwd" ]; and [ "$cwd" != "$PWD" ]
        builtin cd -- "$cwd"
    end
    command rm -f -- "$tmp"
end
