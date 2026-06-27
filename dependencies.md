# Dotfiles Dependencies

This file lists all the packages, dependencies, and resources required by these dotfiles. You can refer to this list when setting up an installation/bootstrap script.

## 📦 System Packages (Pacman)

These packages can be installed directly from the official Arch repositories:

```bash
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
```

---

## AUR Packages (Install via `yay` / `paru`)

These packages are available in the Arch User Repository (AUR):

```bash
yay -S --needed \
  hyprshot \
  grimblast-git \
  python-pywal \
  otf-sf-pro-git \
  ttf-hack-nerd
```

---

## 🖥️ Flatpak Applications

Applications expected to be installed via Flatpak:

```bash
flatpak install flathub app.zen_browser.zen
```

---

## 🎨 Themes & Fonts List

To match the styling referenced in the configuration files:

- **Fonts**:
  - `Hack Nerd Font` (Configured in Kitty & WezTerm)
  - `SF Pro Text` (Configured in Rofi & Hyprlock)
  - `Noto Color Emoji` (Fallback in Kitty & WezTerm)
  - `Noto Sans` (WezTerm window frame)
- **Icons**:
  - `Papirus` icon theme (Configured in Rofi)
- **Colors/Themes**:
  - `pywal` (Generates theme for Kitty and other elements)
  - `catppuccin` (Tmux status line flavor: Mocha)

---

## 🔌 Plugin Managers & Manual Setup

### Neovim (LazyVim)
LazyVim automatically manages plugins via [lazy.nvim](https://github.com/folke/lazy.nvim). On first start, Neovim will clone it and install all configured plugins.

### Tmux Plugin Manager (TPM)
TPM needs to be cloned manually before starting Tmux for the plugins to load:

```bash
git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
```
Once Tmux is started, press `Prefix + I` (default prefix is configured as `Ctrl + Space` in these dotfiles) to install the defined plugins:
- `tmux-sensible`
- `tmux-battery`
- `tmux-cpu`
- `catppuccin/tmux`

---

## 🛠️ Required Custom Scripts (in `~/.local/bin/`)

These custom scripts are referenced in the configs but are not part of this dotfiles repository. You should make sure they exist in your path:

1. **`walset`**: Sourced at Hyprland launch to set the wallpaper and trigger `pywal` theme generation.
2. **`cliphist-rofi-img`**: Rofi clipboard script helper to preview clipboard images.
3. **`toggle-nightlight`**: Triggered by the night light toggle button in SwayNC.
