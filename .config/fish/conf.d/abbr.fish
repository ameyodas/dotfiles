# Shorthands: type one and press Space (or Enter) and it expands into the full command, so what
# you run and what history keeps are real commands. They work in this machine's fish only; over
# SSH the remote shell doesn't know them. `abbr` lists them all; `command gs` still runs Ghostscript.
# % marks where the cursor lands.
status is-interactive; or return

# packages: Arch, the AUR and Flathub (desk/tools/claw). i, r and s alone open the list
abbr -a i    claw install
abbr -a u    claw update
abbr -a r    claw remove
abbr -a s    claw search

# git
abbr -a g    git
abbr -a gs   git status -sb
abbr -a ga   git add
abbr -a gaa  git add -A
abbr -a gc   --set-cursor 'git commit -m "%"'
abbr -a gca  git commit --amend --no-edit
abbr -a gp   git push
abbr -a gpf  git push --force-with-lease
abbr -a gl   git pull
abbr -a glo  git log --oneline --graph --decorate -20
abbr -a gd   git diff
abbr -a gds  git diff --staged
abbr -a gco  git checkout
abbr -a gsw  git switch
abbr -a gb   git branch
abbr -a gst  git stash
abbr -a gstp git stash pop
abbr -a grb  git rebase
abbr -a gcl  git clone

# docker
abbr -a d    docker
abbr -a dps  docker ps
abbr -a dex  --set-cursor 'docker exec -it % sh'
abbr -a dc   docker compose
abbr -a dcu  docker compose up -d
abbr -a dcd  docker compose down
abbr -a dcl  docker compose logs -f

# full-screen git and docker (riced: desk/theme/theme-lazy.py)
abbr -a lg   lazygit
abbr -a lzd  lazydocker

# kubernetes
abbr -a k    kubectl
