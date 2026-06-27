#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -e

# Define colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}=================================================="
echo -e "         Ameyo's Dotfiles Setup Script"
echo -e "==================================================${NC}\n"

# Helper function to ask yes/no questions
ask_confirm() {
    local prompt="$1"
    local default="$2"
    local reply

    if [ "$default" = "Y" ]; then
        prompt="$prompt [Y/n] "
    elif [ "$default" = "N" ]; then
        prompt="$prompt [y/N] "
    else
        prompt="$prompt [y/n] "
    fi

    while true; do
        read -rp "$prompt" reply
        if [ -z "$reply" ]; then
            reply="$default"
        fi
        case "$reply" in
            [Yy]* ) return 0 ;;
            [Nn]* ) return 1 ;;
            * ) echo "Please answer yes or no." ;;
        esac
    done
}

# 1. Check if running on Arch Linux
if [ ! -f /etc/arch-release ]; then
    echo -e "${YELLOW}Warning: This script is optimized for Arch Linux. Some commands might fail on other distributions.${NC}"
    if ! ask_confirm "Do you want to proceed anyway?" "N"; then
        echo -e "${RED}Aborting installation.${NC}"
        exit 1
    fi
fi

# 2. Install official packages using pacman
if ask_confirm "Step 1: Install system packages via pacman?" "Y"; then
    echo -e "${BLUE}Installing official packages...${NC}"
    sudo pacman -S --needed \
        hyprland \
        hyprpaper \
        hypridle \
        hyprlock \
        waybar \
        swaync \
        rofi \
        wofi \
        wlogout \
        polkit-gnome \
        brightnessctl \
        pamixer \
        pavucontrol \
        power-profiles-daemon \
        networkmanager \
        bluez-utils \
        wl-clipboard \
        cliphist \
        kitty \
        wezterm \
        fish \
        starship \
        zoxide \
        fzf \
        fastfetch \
        tmux \
        yazi \
        btop \
        flatpak \
        dolphin \
        neovim \
        git \
        ripgrep \
        fd \
        unzip \
        gcc \
        noto-fonts \
        noto-fonts-emoji \
        papirus-icon-theme
else
    echo -e "${YELLOW}Skipping pacman packages installation.${NC}"
fi

# 3. Install AUR packages using yay
if ask_confirm "Step 2: Install AUR packages (hyprshot, grimblast, pywal, fonts)?" "Y"; then
    if ! command -v yay &> /dev/null; then
        echo -e "${YELLOW}yay not found. Attempting to install yay...${NC}"
        if ask_confirm "Would you like to build and install yay?" "Y"; then
            sudo pacman -S --needed base-devel git
            git clone https://aur.archlinux.org/yay.git /tmp/yay-build
            cd /tmp/yay-build
            makepkg -si --noconfirm
            cd -
            rm -rf /tmp/yay-build
        else
            echo -e "${RED}AUR installation skipped (no AUR helper found).${NC}"
        fi
    fi

    if command -v yay &> /dev/null; then
        echo -e "${BLUE}Installing AUR packages...${NC}"
        yay -S --needed \
            hyprshot \
            grimblast-git \
            python-pywal \
            otf-sf-pro-git \
            ttf-hack-nerd
    fi
else
    echo -e "${YELLOW}Skipping AUR packages installation.${NC}"
fi

# 4. Install Flatpak apps
if ask_confirm "Step 3: Install Flatpak apps (Zen Browser)?" "Y"; then
    echo -e "${BLUE}Installing Zen Browser via Flatpak...${NC}"
    flatpak install -y flathub app.zen_browser.zen
else
    echo -e "${YELLOW}Skipping Flatpak installations.${NC}"
fi

# 5. Set up Tmux Plugin Manager (TPM)
if ask_confirm "Step 4: Clone Tmux Plugin Manager (TPM)?" "Y"; then
    if [ ! -d "$HOME/.tmux/plugins/tpm" ]; then
        echo -e "${BLUE}Cloning TPM...${NC}"
        mkdir -p "$HOME/.tmux/plugins"
        git clone https://github.com/tmux-plugins/tpm "$HOME/.tmux/plugins/tpm"
        echo -e "${GREEN}TPM cloned successfully.${NC}"
    else
        echo -e "${YELLOW}TPM is already installed at ~/.tmux/plugins/tpm.${NC}"
    fi
else
    echo -e "${YELLOW}Skipping TPM setup.${NC}"
fi

# 6. Stow configurations
if ask_confirm "Step 5: Stow configurations to ~/.config?" "Y"; then
    echo -e "${BLUE}Symlinking configurations using stow...${NC}"
    
    # Ensure Stow is installed
    if ! command -v stow &> /dev/null; then
        echo -e "${YELLOW}stow not found. Installing stow via pacman...${NC}"
        sudo pacman -S --needed stow
    fi
    
    # Ensure ~/.config exists
    mkdir -p "$HOME/.config"
    # Execute stow from the repository directory targeting ~/.config
    stow -t "$HOME/.config" .config
    echo -e "${GREEN}Dotfiles symlinked successfully.${NC}"
else
    echo -e "${YELLOW}Skipping stowing configurations.${NC}"
fi

# 7. Final reminder
echo -e "\n${GREEN}=================================================="
echo -e "                Setup Complete!"
echo -e "==================================================${NC}"
echo -e "Note the following manual dependencies:"
echo -e "1. Make sure your shell is set to fish: ${BLUE}chsh -s \$(which fish)${NC}"
echo -e "2. Open tmux and press ${BLUE}Ctrl + Space${NC} followed by ${BLUE}I${NC} to install Tmux plugins."
echo -e "3. Neovim plugins will install automatically on first launch: ${BLUE}nvim${NC}"
echo -e "4. Ensure you have the following custom scripts in your PATH (~/.local/bin/):"
echo -e "   - ${YELLOW}walset${NC} (runs on Hyprland startup)"
echo -e "   - ${YELLOW}cliphist-rofi-img${NC} (clipboard history image preview)"
echo -e "   - ${YELLOW}toggle-nightlight${NC} (SwayNC night light switch)"
echo -e "=================================================="
