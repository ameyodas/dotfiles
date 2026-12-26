function pacman --description 'pacman; installs, updates and removals get the clean screen (desk pac-view)'
    # typed without sudo: it asks for the password itself. `command pacman` or PAC_PLAIN=1 is the plain one
    if string match -qr '^-(S(?!.*[silgcphVv])|U(?!.*[phv])|R(?!.*[phv]))[a-z]*$' -- $argv[1]; and isatty stdout; and not set -q PAC_PLAIN
        desk pac-view sudo pacman $argv
    else
        command pacman $argv
    end
end
