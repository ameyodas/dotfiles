# Done notifications: when a command ran 30s+ (builds, installs, tests…) and you've switched
# away from its terminal, get a notification with how long it took and whether it failed.
# Interactive programs (editors, ssh, monitors…) are ignored.

set -g __done_min_ms 30000
set -g __done_ignore nvim vim vi nano less more man ssh mosh tmux btop htop top watch yazi lazygit lazydocker fastfetch claude

function __done_notify --on-event fish_postexec
    set -l code $status
    status is-interactive; or return
    test -n "$CMD_DURATION"; and test "$CMD_DURATION" -ge $__done_min_ms; or return

    set -l first (string split -f1 ' ' -- (string trim -- $argv[1]))
    contains -- $first $__done_ignore; and return

    # still looking at this terminal? then no notification needed
    if set -q KITTY_PID; and command -q hyprctl; and command -q jq
        set -l active (hyprctl -j activewindow 2>/dev/null | jq -r '.pid // empty')
        test "$active" = "$KITTY_PID"; and return
    end

    set -l secs (math -s0 $CMD_DURATION / 1000)
    set -l took "$secs"s
    if test $secs -ge 60
        set took (math -s0 $secs / 60)m(math -s0 $secs % 60)s
    end
    set -l cmd (string shorten -m 90 -- $argv[1])

    if test $code -eq 0
        notify-send -a Terminal -i utilities-terminal "✓ Done in $took" "$cmd"
    else
        notify-send -a Terminal -i dialog-error "✗ Failed (exit $code) after $took" "$cmd"
    end
end
