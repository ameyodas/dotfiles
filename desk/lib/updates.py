"""Which updates only take effect after a restart or a new login (pac-view's plan, the updates tray icon).

system/pacman/after-update has its own list of the first kind: root runs that one, so it's kept apart.
"""
import re

REBOOT = re.compile(r"linux(-lts|-zen|-hardened)?|nvidia(-open|-lts|-dkms|-open-dkms|-utils)?|(amd|intel)-ucode|systemd|glibc")
RELOGIN = re.compile(r"hyprland|aquamarine|mesa|sddm|pipewire|wireplumber")


def after(name):
    return "reboot after" if REBOOT.fullmatch(name) else "log in again after" if RELOGIN.fullmatch(name) else ""
