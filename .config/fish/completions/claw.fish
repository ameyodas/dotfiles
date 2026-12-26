# claw: packages from Arch, the AUR and Flathub (desk/tools/claw in the dotfiles)
complete -c claw -f
complete -c claw -n __fish_is_first_arg -a install -d "install packages, or browse"
complete -c claw -n __fish_is_first_arg -a search -d "search names and descriptions"
complete -c claw -n __fish_is_first_arg -a update -d "update everything, or only the AUR packages and Flatpaks you name"
complete -c claw -n "__fish_seen_subcommand_from update" -a "(pacman -Qmq; flatpak list --app --columns=application 2>/dev/null)"
complete -c claw -n __fish_is_first_arg -a remove -d "remove packages, or list what you installed"
complete -c claw -n "__fish_seen_subcommand_from install" -a "(__fish_print_pacman_packages 2>/dev/null)"
complete -c claw -n "__fish_seen_subcommand_from remove" -a "(__fish_print_pacman_packages --installed 2>/dev/null)"
