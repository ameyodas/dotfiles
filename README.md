# Arch Linux Dotfiles

This repository contains my personal **Arch Linux dotfiles**, primarily from `~/.config`.  
They are curated to include only **important, hand-tuned configuration files** while discarding caches, runtime state, and application junk.

## 📂 Structure

The repo mirrors the structure of `~/.config`:

- **nvim/** – Neovim configuration (plugins, LSP, UI tweaks)  
- **fish/** – Fish shell settings and custom prompt  
- **btop/** – Resource monitor theme & layout  
- **neofetch/** – System info display settings  

### KDE / Plasma configs
- `plasma-org.kde.plasma.desktop-appletsrc` – Plasma panel and widget layout  
- `plasmashellrc`, `plasmanotifyrc`, `plasma-nm` – Shell, notification, and network tweaks  
- `powerdevilrc`, `powermanagementprofilesrc` – Power management  
- `kdeglobals` – Theme and font settings  
- `kglobalshortcutsrc`, `khotkeysrc`, `krunnerrc` – Custom shortcuts and hotkeys  
- `kwinrc`, `kwinrulesrc`, `kwinoutputconfig.json` – Window manager settings  
- `dolphinrc` – File manager preferences  
- `spectaclerc` – Screenshot tool preferences  

### Misc configs
- `user-dirs.dirs` / `user-dirs.locale` – XDG user directory mappings  
- `touchpadxlibinputrc` – Touchpad configuration  
- `konsolerc`, `yakuakerc` – Terminal settings  

Everything else (Akonadi, cache files, browser data, auto-generated configs) has been **excluded on purpose**.

## 🔧 Installation

Clone the repo:
```bash
git clone https://github.com/ameyodas/dotfiles.git ~/dotfiles
```

Run the installer (fish shell):
```bash
cd ~/dotfiles
chmod +x install.fish
./install.fish
```
