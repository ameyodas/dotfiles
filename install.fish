#!/usr/bin/env fish

# Target config directory
set CONFIG_DIR ~/.config
set DOTFILES_DIR (realpath (dirname (status --current-filename)))

# List of dotfiles/folders to symlink
set DOTFILES nvim fish btop neofetch \
    konsolerc yakuakerc \
    plasma-org.kde.plasma.desktop-appletsrc \
    plasmashellrc plasmanotifyrc plasma-nm \
    powerdevilrc powermanagementprofilesrc \
    kdeglobals kglobalshortcutsrc khotkeysrc krunnerrc \
    kwinrc kwinrulesrc kwinoutputconfig.json \
    dolphinrc spectaclerc \
    user-dirs.dirs user-dirs.locale \
    touchpadxlibinputrc

echo "🔗 Installing dotfiles from $DOTFILES_DIR to $CONFIG_DIR"

for file in $DOTFILES
    set target $CONFIG_DIR/$file
    set source $DOTFILES_DIR/$file

    if test -e $target
        echo "📦 Backing up $target -> $target.bak"
        mv $target $target.bak
    end

    echo "➡️  Linking $source -> $target"
    ln -s $source $target
end

echo "✅ Done!"
