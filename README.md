# Dotfiles

Personal dotfiles for my **Arch Linux** setup.

These configs are managed using **GNU Stow** so they can be easily symlinked into the home directory.

## Included Configs

- `btop/` – system resource monitor
- `fastfetch/` – system information display
- `fish/` – fish shell configuration
- `hypr/` – hyprland, hyprlock config
- `kitty/` – kitty terminal config
- `nvim/` – Neovim configuration
- `starship.toml` – starship prompt configuration
- `tmux/` – tmux terminal multiplexer config
- `waybar/` – waybar statusbar config
- `wezterm/` – WezTerm terminal config
- `rofi/` – rofi launcher config
- `wofi/` – wofi launcher config
- `yazi/` – yazi file manager config


## Requirements

- Arch Linux (or similar Linux distro)
- `stow`
- Applications corresponding to the configs above

Install stow if needed:

```bash
sudo pacman -S stow
```

## Usage

Clone the repository:

```bash
git clone https://github.com/ameyodas/dotfiles.git
cd dotfiles
```

You can use the interactive setup script to install dependencies, clone plugin managers, and symlink configurations:

```bash
./setup.sh
```

Or manually use **stow** to create symlinks:

```bash
mkdir -p ~/.config
stow -t ~/.config .config
```

## Notes

- Each directory mirrors the structure inside `~/.config/`.
- Stow creates symlinks instead of copying files, so changes here immediately apply to your system.

