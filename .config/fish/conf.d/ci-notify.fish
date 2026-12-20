# CI notifications: after a successful `git push` (or `gp`), a quiet notification says when the
# pushed commit's GitHub checks pass or fail, with Open. Nothing for repos without CI.
# The watching happens in the background (desk ci-watch); the prompt comes back at once.

function __ci_notify --on-event fish_postexec
    set -l code $status
    test $code -eq 0; or return
    status is-interactive; or return
    set -q SSH_CONNECTION; and return                 # on a server: no desktop to notify
    string match -qr '^\s*git\s+(-C\s+\S+\s+)?push\b' -- $argv[1]; or return
    command -q gh; and command -q desk; or return
    set -l dir $PWD
    set -l m (string match -r '^\s*git\s+-C\s+(\S+)' -- $argv[1])
    test -n "$m[2]"; and set dir (path resolve -- (string replace -r "^~" $HOME -- $m[2]))
    desk ci-watch $dir
end
