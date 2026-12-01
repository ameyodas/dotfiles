#!/bin/bash
# Sounds for hardware events (runs as sound-events.service):
#   charger plugged in / out   -> sound.sh plug / unplug
#   USB device added / removed -> sound.sh device-in / device-out
# Listens to udev, so it only wakes up when something actually happens.
SOUND="$HOME/.config/hypr/scripts/sound.sh"

ac_online() { cat /sys/class/power_supply/A{C,DP}*/online 2>/dev/null | head -1; }
ac=$(ac_online)
last=0

udevadm monitor --udev --property --subsystem-match=power_supply --subsystem-match=usb/usb_device |
while IFS= read -r line; do
    case "$line" in
        ACTION=*) action=${line#ACTION=} ;;
        SUBSYSTEM=*) subsystem=${line#SUBSYSTEM=} ;;
        POWER_SUPPLY_TYPE=*) pstype=${line#POWER_SUPPLY_TYPE=} ;;
        POWER_SUPPLY_ONLINE=*) online=${line#POWER_SUPPLY_ONLINE=} ;;
        "")   # end of one event
            if [ "$subsystem" = power_supply ] && [ "$pstype" = Mains ] && [ -n "$online" ] && [ "$online" != "$ac" ]; then
                ac=$online
                [ "$online" = 1 ] && "$SOUND" plug || "$SOUND" unplug
            elif [ "$subsystem" = usb ] && { [ "$action" = add ] || [ "$action" = remove ]; }; then
                now=$(date +%s%3N)
                if [ $(( now - last )) -gt 800 ]; then    # a hub with devices on it: one sound
                    last=$now
                    [ "$action" = add ] && "$SOUND" device-in || "$SOUND" device-out
                fi
            fi
            action="" subsystem="" pstype="" online="" ;;
    esac
done
