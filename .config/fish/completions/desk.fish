# desk: the desktop's scripts by name (desk/desk in the dotfiles)
complete -c desk -f -n __fish_is_first_arg -a "(desk --list 2>/dev/null | string replace -r '^\S+\s+(\S+)\s+(.*)' '\$1\t\$2')"
complete -c desk -f -n __fish_is_first_arg -l list -d "every command and what it does"
complete -c desk -f -n __fish_is_first_arg -l path -d "the file a command runs"
complete -c desk -f -n __fish_is_first_arg -l check -d "lint and check the scripts"
complete -c desk -f -n __fish_is_first_arg -l index -d "rewrite desk/README.md"
