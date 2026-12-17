#!/bin/bash
# Low-battery pop-ups (runs as the battery-notify user service).
#   <= low (30%) while discharging -> "Battery low" notification
#   <= critical (15%) while discharging -> "Battery critically low", urgency critical
#                               (swaync keeps critical notifications on screen until dismissed)
# Each warning fires once per discharge; plugging in (or charging back above the level) re-arms it.
# Levels: [battery] low / critical in ~/.config/desk/config.toml. Test overrides: BAT_DIR=/path/to/fake/battery INTERVAL=1 desk battery-notify

INTERVAL=${INTERVAL:-30}
. "$(dirname "$(readlink -f "$0")")/../lib/desklib.sh"   # setting: ~/.config/desk/config.toml
LOW=$(setting battery low 30); CRITICAL=$(setting battery critical 15)   # [battery] in the config
BAT_DIR=${BAT_DIR:-$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1)}
[ -r "$BAT_DIR/capacity" ] || { echo "battery-notify: no battery found" >&2; exit 0; }

warned30=0; warned15=0
while :; do
    cap=$(cat "$BAT_DIR/capacity" 2>/dev/null); st=$(cat "$BAT_DIR/status" 2>/dev/null)
    if [ -n "$cap" ]; then
        if [ "$st" = "Discharging" ]; then
            if [ "$cap" -le "$CRITICAL" ] && [ $warned15 = 0 ]; then
                desk sound battery-critical
                notify-send -u critical -a Battery -i battery-caution-symbolic \
                    -h string:x-canonical-private-synchronous:battery-low \
                    "Battery critically low · ${cap}%" "Plug in now to avoid shutting down."
                warned15=1; warned30=1
            elif [ "$cap" -le "$LOW" ] && [ $warned30 = 0 ]; then
                desk sound battery-low
                notify-send -u normal -a Battery -i battery-low-symbolic \
                    -h string:x-canonical-private-synchronous:battery-low \
                    "Battery low · ${cap}%" "Consider plugging in your charger."
                warned30=1
            fi
        else
            # charging / full / not charging: re-arm both warnings
            warned30=0; warned15=0
        fi
        # charged back above a level (e.g. briefly plugged in): re-arm that level
        [ "$cap" -gt "$LOW" ] && warned30=0
        [ "$cap" -gt "$CRITICAL" ] && warned15=0
    fi
    sleep "$INTERVAL"
done
