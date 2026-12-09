#!/bin/bash
# SSH menu (Super+T): saved hosts from ~/.ssh/config plus everything you've ssh'd into
# (this menu's history + fish history), most recently used first. Running port forwards show on top.
# A dot after each name shows whether the host is reachable right now (green) or not (grey).
#
# Pick a host -> Connect (kitty, kitten ssh) · Browse files (Dolphin) · Forward a port
#                · Install my key · Copy ssh command · Save to / edit in ~/.ssh/config
# Bottom rows: New connection… · Copy my public key · Edit SSH config
#
# Passwords are asked right here in the menu (skipped for hosts that log in with a key), then handed
# to ssh once through ssh-askpass.sh and deleted. Never stored.
pidof -q rofi && { pkill -x rofi; exit 0; }   # its key (or pill) again: close the open menu instead
here="$(dirname "$(readlink -f "$0")")"
source "$here/menu-lib.sh"
NOTE_APP="SSH"; NOTE_ICON="network-server"

state="${XDG_STATE_HOME:-$HOME/.local/state}/ssh-menu"; recent="$state/recent"
mkdir -p "$state"
pubkey="$HOME/.ssh/id_ed25519.pub"
FWD=(ssh -f -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30)   # port forwards start with exactly this
fwd_file="${XDG_RUNTIME_DIR:-/tmp}/ssh-menu-forwards"

I_SAVED=$'\U0000eb1f' I_RECENT=$'\U0000ebea' I_SSH=$'\U0000ebdc' I_NEW=$'\U0000eb0b' I_KEY=$'\U0000eac7'
I_EDIT=$'\U0000eb04' I_COPY=$'\U0000ea7a' I_FOLDER=$'\U0000eaad' I_FWD=$'\U0000f1f4' I_SAVE=$'\U0000eb62'
ACCENT="#7aa2f7" DIM="#9a9aa2" GREEN="#6ec882"

ago() {   # epoch -> "3d ago" in $REPLY
    local d=$(( EPOCHSECONDS - $1 )); REPLY=""
    [ "$1" -gt 0 ] || return
    if   (( d < 60 ));         then REPLY="just now"
    elif (( d < 3600 ));       then REPLY="$((d / 60))m ago"
    elif (( d < 86400 ));      then REPLY="$((d / 3600))h ago"
    elif (( d < 86400 * 30 )); then REPLY="$((d / 86400))d ago"
    else printf -v REPLY '%(%b %Y)T' "$1"; fi
}

# "ssh -p 22 user@host"  ->  P_DEST=user@host P_PORT=22   (returns 1 if it isn't a plain login)
parse_ssh() {
    local -a t; read -ra t <<<"$1"; local i=1 port="" dest=""; P_DEST="" P_PORT=""
    [ "${t[0]}" = kitten ] && i=2
    while (( i < ${#t[@]} )); do
        case "${t[$i]}" in
            -p) port=${t[$((i + 1))]}; i=$((i + 2)) ;;
            -p*) port=${t[$i]#-p}; i=$((i + 1)) ;;
            -[bcDEeFIiJLlmOoQRSWw]) i=$((i + 2)) ;;       # options that take a value
            -*) i=$((i + 1)) ;;
            *) dest=${t[$i]}; break ;;
        esac
    done
    dest=${dest#ssh://}
    [[ $dest == *:* ]] && { port=${dest##*:}; dest=${dest%:*}; }   # user@host:port shorthand
    [[ $dest =~ ^[A-Za-z0-9._@-]+$ && $port =~ ^[0-9]*$ ]] || return 1
    P_DEST=$dest P_PORT=$port
}

# ~/.ssh/config hosts:  alias <TAB> user@hostname <TAB> logs-in-with-key(0/1)
cfg_hosts() {
    awk 'function flush(  i) { for (i = 1; i <= n; i++) printf "%s\t%s%s\t%d\n", names[i], (user ? user "@" : ""), (hn ? hn : names[i]), key; n = 0 }
         tolower($1) == "host"  { flush(); for (i = 2; i <= NF; i++) if ($i !~ /[*?!]/) names[++n] = $i; user = hn = ""; key = 0; next }
         tolower($1) == "match" { flush(); next }
         tolower($1) == "hostname" { hn = $2 }
         tolower($1) == "user"     { user = $2 }
         tolower($1) == "identityfile" { key = 1 }
         END { flush() }' ~/.ssh/config 2>/dev/null
}

# every past connection:  epoch <TAB> ssh command
history_cmds() {
    [ -f "$recent" ] && cat "$recent"
    awk '/^- cmd: (kitten )?ssh / { c = $0; sub(/^- cmd: /, "", c); getline w
                                     if (w ~ /^  when: /) { sub(/^  when: /, "", w); print w "\t" c } }' \
        ~/.local/share/fish/fish_history 2>/dev/null
}

# ---------- helpers that run ssh ----------

ssh_args() { [ -n "$2" ] && printf '%s\n' -p "$2"; printf '%s\n' "$1"; }   # dest port -> args, one per line
remember() { printf '%s\tssh %s\n' "$(date +%s)" "$(ssh_args "$1" "$2" | tr '\n' ' ' | sed 's/ $//')" >> "$recent"; }

# ask for the password (skipped for key hosts); sets $pw. Returns 1 on Esc.
get_password() {
    pw=""
    [ "$haskey" = 1 ] && return 0
    pw=$(ask "Password for <b>$(printf '%s' "$label" | esc)</b>" "Password · leave empty to use your key" -password) || return 1
}

# run "$@" with ssh prompts going to ssh-askpass.sh, which hands over $pw once
with_pw() {
    local f=""
    if [ -n "$pw" ]; then
        f=$(umask 077; mktemp "${XDG_RUNTIME_DIR:-/tmp}/ssh-menu.XXXXXX")
        printf '%s' "$pw" > "$f"
        setsid sh -c 'sleep 60; rm -f "$1"' _ "$f" >/dev/null 2>&1 < /dev/null &   # gone within a minute regardless
    fi
    SSH_ASKPASS="$here/ssh-askpass.sh" SSH_ASKPASS_REQUIRE=force SSH_MENU_PW="$f" "$@"
}

connect() {
    get_password || return
    remember "$dest" "$port"
    mapfile -t a < <(ssh_args "$dest" "$port")
    # keep the window open only if ssh itself failed (exit 255), so the error can be read
    with_pw setsid kitty --title "ssh $label" sh -c \
        'kitten ssh "$@"; [ $? -eq 255 ] && { printf "\n\033[2mConnection failed · press any key to close\033[0m"; read -rn1 _; }' \
        _ "${a[@]}" >/dev/null 2>&1 < /dev/null &
}

forward() {
    local spec l r
    spec=$(ask "Forward a port from <b>$(printf '%s' "$label" | esc)</b> to this laptop" "8080   or   local:remote, e.g. 3000:8080") || return
    spec=${spec// /}
    [[ $spec =~ ^([0-9]+)(:([0-9]+))?$ ]] || { [ -n "$spec" ] && note "Not a port" "Use 8080 or 3000:8080"; return; }
    l=${BASH_REMATCH[1]}; r=${BASH_REMATCH[3]:-$l}
    get_password || return
    mapfile -t a < <(ssh_args "$dest" "$port")
    if err=$(with_pw timeout 30 "${FWD[@]}" -L "$l:localhost:$r" "${a[@]}" 2>&1 < /dev/null); then
        remember "$dest" "$port"
        fpid=$(pgrep -nf "^${FWD[*]} -L $l:localhost:$r ")
        [ -n "$fpid" ] && printf '%s\t%s\t%s\n' "$fpid" "$l:localhost:$r" "${a[-1]}" >> "$fwd_file"
        (
            act=$(notify-send -a SSH -i network-server -A open="Open in browser" \
                "Forwarding localhost:$l → $label:$r" "Stop it from the top of the SSH menu (Super+T)")
            [ "$act" = open ] && xdg-open "http://localhost:$l"
        ) >/dev/null 2>&1 < /dev/null &
    else
        note "Couldn't forward port $l" "$(printf '%s' "$err" | grep -v '^Warning' | tail -2)"
    fi
}

install_key() {
    get_password || return
    mapfile -t a < <(ssh_args "$dest" "$port")
    if err=$(with_pw timeout 40 ssh-copy-id -i "$pubkey" "${a[@]}" 2>&1 < /dev/null); then
        remember "$dest" "$port"
        if grep -q 'already exist' <<<"$err"; then note "Key already on $label" "You can log in without a password"
        else note "Key installed on $label" "No password needed from now on"; fi
    else
        note "Couldn't install key on $label" "$(printf '%s' "$err" | grep -vE '^(/usr/bin/ssh-copy-id: INFO|Warning)' | tail -2)"
    fi
}

save_to_config() {
    local alias user host
    alias=$(ask "Save <b>$(printf '%s' "$label" | esc)</b> to ~/.ssh/config as…" "Short name, e.g. minio") || return
    alias=${alias// /-}; [ -n "$alias" ] || return
    if grep -qiE "^\s*Host\s+(.*\s)?${alias}(\s|$)" ~/.ssh/config 2>/dev/null; then note "“$alias” already exists" "Pick another name"; return; fi
    [[ $dest == *@* ]] && { user=${dest%@*}; host=${dest#*@}; } || host=$dest
    cp ~/.ssh/config ~/.ssh/config.bak 2>/dev/null
    { printf '\nHost %s\n  HostName %s\n' "$alias" "$host"
      [ -n "$user" ] && printf '  User %s\n' "$user"
      [ -n "$port" ] && printf '  Port %s\n' "$port"; } >> ~/.ssh/config
    note "Saved as “$alias”" "ssh $alias · previous config in ~/.ssh/config.bak"
}

edit_config() {   # $1 = alias to jump to (optional)
    local line=""
    [ -n "$1" ] && line=$(grep -niE "^\s*Host\s+(.*\s)?$1(\s|$)" ~/.ssh/config | head -1 | cut -d: -f1)
    setsid kitty --title "ssh config" nvim ${line:++$line} ~/.ssh/config >/dev/null 2>&1 < /dev/null &
}

# ---------- build the list ----------

declare -A ts saved detail haskeys
keys=()
add_key() { [ -n "${ts[$1]+x}" ] || { keys+=("$1"); ts[$1]=0; }; }

declare -A alias_for   # host / user@host / alias -> saved alias, so past "ssh me@devbox" counts as the saved host
while IFS=$'\t' read -r alias uh key; do
    k="$alias|"; add_key "$k"; saved[$k]=1; detail[$k]=$uh; haskeys[$k]=$key
    u=""; [[ $uh == *@* ]] && u=${uh%@*}
    alias_for[$alias]=$alias; alias_for[${uh#*@}]=$alias
    [ -n "$u" ] && { alias_for[$u@$alias]=$alias; alias_for[$uh]=$alias; }
done < <(cfg_hosts)

while IFS=$'\t' read -r when cmd; do
    parse_ssh "$cmd" || continue; d=$P_DEST p=$P_PORT
    [[ -n $d && $when =~ ^[0-9]+$ ]] || continue
    [[ -z $p && -n ${alias_for[$d]} ]] && d=${alias_for[$d]}
    k="$d|$p"; add_key "$k"
    [ "$when" -gt "${ts[$k]}" ] && ts[$k]=$when
done < <(history_cmds)

# saved hosts first, then the 20 most recent others; each group most recently used first
by_recency() { for k in "$@"; do printf '%s\t%s\n' "${ts[$k]}" "$k"; done | sort -s -t$'\t' -k1,1nr | cut -f2; }
sv=(); ot=(); for k in "${keys[@]}"; do if [ -n "${saved[$k]}" ]; then sv+=("$k"); else ot+=("$k"); fi; done
mapfile -t keys < <(by_recency "${sv[@]}"; by_recency "${ot[@]}" | head -n 20)

# ---------- online status dots ----------
# Every host's ssh port is probed in parallel (address and port resolved through ~/.ssh/config).
# The menu waits only until every host that was up last time has answered (at most 0.4 s): those get
# a fresh dot, the rest show the dot from last time (cached in $XDG_RUNTIME_DIR) and are updated in
# the background for next time.
# Green = ssh port reachable, grey = not reachable, no dot = not checked yet / behind a jump host.
status_cache="${XDG_RUNTIME_DIR:-/tmp}/ssh-menu-status"
probe() {   # key -> "key <TAB> 1|0|?"
    local k=$1 d=${1%|*} p=${1#*|} cfg h=${1%|*} port=${1#*|} s=0
    h=${h#*@}
    if [ -n "${saved[$k]}" ]; then                        # saved alias: let ssh resolve HostName/Port/ProxyJump
        cfg=$(ssh -G ${p:+-p "$p"} "$d" 2>/dev/null)
        if grep -qiE '^(proxyjump|proxycommand) ' <<<"$cfg"; then printf '%s\t?\n' "$k"; return; fi
        h=$(awk '$1 == "hostname" { print $2; exit }' <<<"$cfg"); port=$(awk '$1 == "port" { print $2; exit }' <<<"$cfg")
    fi
    timeout 2 bash -c 'exec 3<>"/dev/tcp/$0/$1"' "$h" "${port:-22}" 2>/dev/null && s=1
    printf '%s\t%s\n' "$k" "$s"
}
fresh=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/ssh-menu-probe.XXXXXX")
(
    ( for k in "${keys[@]}"; do probe "$k" & done; wait ) > "$fresh"
    { cat "$status_cache" 2>/dev/null; cat "$fresh"; } \
        | awk -F'\t' '{ s[$1] = $2 } END { for (k in s) print k "\t" s[k] }' > "$status_cache.tmp" \
        && mv "$status_cache.tmp" "$status_cache"
    rm -f "$fresh"
) > /dev/null 2>&1 < /dev/null &
probing=$!
declare -A online
[ -f "$status_cache" ] && while IFS=$'\t' read -r k s; do online[$k]=$s; done < "$status_cache"
expect=0; for k in "${keys[@]}"; do [ "${online[$k]}" != 0 ] && expect=$((expect + 1)); done   # up or unknown last time
for _ in $(seq 10); do    # at most 0.2 s: the rest keeps checking in the background for next time
    kill -0 "$probing" 2>/dev/null || break
    got=$(awk -F'\t' 'NR == FNR { if ($2 != 0) want[$1]; next } ($1 in want) && NF == 2 { n++ } END { print n + 0 }' \
          "$status_cache" "$fresh" 2>/dev/null)
    [ -f "$status_cache" ] || got=$(grep -c $'\t1$' "$fresh" 2>/dev/null)
    (( ${got:-0} >= expect )) && break
    sleep 0.02
done
for src in "$status_cache" "$fresh"; do
    [ -f "$src" ] && while IFS=$'\t' read -r k s; do online[$k]=$s; done < "$src"
done
dot() {   # key -> status dot markup in $REPLY
    case "${online[$1]}" in
        1) REPLY=" <span foreground=\"$GREEN\" size=\"small\" rise=\"1pt\">●</span>" ;;
        0) REPLY=' <span foreground="#5c5c62" size="small" rise="1pt">●</span>' ;;
        *) REPLY="" ;;
    esac
}

# running port forwards started from here:  pid <TAB> spec <TAB> dest   (pids kept in $fwd_file;
# a pid only counts while /proc still shows our ssh command line for it)
fwds=()
if [ -f "$fwd_file" ]; then
    while IFS=$'\t' read -r fpid spec fdest; do
        mapfile -d "" -t argv 2>/dev/null < "/proc/$fpid/cmdline" || continue
        [ "${argv[*]:0:${#FWD[@]}}" = "${FWD[*]}" ] && [ "${argv[-1]}" = "$fdest" ] && fwds+=("$fpid"$'\t'"$spec"$'\t'"$fdest")
    done < "$fwd_file"
    printf '%s\n' "${fwds[@]}" | grep . > "$fwd_file"
fi

rows=()
for f in "${fwds[@]}"; do
    IFS=$'\t' read -r _ spec fdest <<<"$f"; IFS=: read -r l _ r <<<"$spec"
    rows+=("$(row "$I_FWD" "localhost:$l → $fdest:$r" "running · select to stop" "$GREEN")")
done
for k in "${keys[@]}"; do
    d=${k%|*}; p=${k#*|}; lbl=$d; [ -n "$p" ] && lbl="$d:$p"
    ago "${ts[$k]}"; when=$REPLY; dot "$k"; mark=$REPLY
    if [ -n "${saved[$k]}" ]; then rowv r "$I_SAVED" "$lbl" "${detail[$k]}${when:+ · $when}" "$ACCENT" "$mark"
    else                           rowv r "$I_RECENT" "$lbl" "$when" "$DIM" "$mark"; fi
    rows+=("$r")
done
rows+=("$(row "$I_NEW" 'New connection…' 'user@host or user@host:port')")
rows+=("$(row "$I_KEY" 'Copy my public key' "$(basename "$pubkey")")")
rows+=("$(row "$I_EDIT" 'Edit SSH config' '~/.ssh/config')")

nsaved=0; for k in "${keys[@]}"; do [ -n "${saved[$k]}" ] && nsaved=$((nsaved + 1)); done
nup=0; for k in "${keys[@]}"; do [ "${online[$k]}" = 1 ] && nup=$((nup + 1)); done
head="SSH · $nsaved saved · $(( ${#keys[@]} - nsaved )) recent · $nup online"
(( ${#fwds[@]} )) && head+=" · ${#fwds[@]} forward$([ ${#fwds[@]} -gt 1 ] && echo s) running"

i=$(printf '%s\n' "${rows[@]}" | menu "$head" search 12)
[ -n "$i" ] || exit 0
nf=${#fwds[@]}; nh=${#keys[@]}

# a running forward -> stop it
if (( i < nf )); then
    IFS=$'\t' read -r fpid spec fdest <<<"${fwds[$i]}"
    kill "$fpid" && note "Stopped forwarding" "localhost:${spec%%:*} → $fdest"
    exit 0
fi
i=$((i - nf))

# bottom rows
if (( i >= nh )); then
    case $((i - nh)) in
        0)  input=$(ask "New connection" "user@host   or   user@host:port") || exit 0
            parse_ssh "ssh $input"; dest=$P_DEST port=$P_PORT
            [ -n "$dest" ] || { [ -n "$input" ] && note "Couldn't read that address" "$input"; exit 0; }
            label=$dest; [ -n "$port" ] && label="$dest:$port"; haskey=0
            connect ;;
        1)  [ -f "$pubkey" ] || { note "No key at ${pubkey/#$HOME/\~}" "Create one with: ssh-keygen -t ed25519"; exit 0; }
            wl-copy < "$pubkey" && note "Public key copied" "$(cut -d' ' -f3 "$pubkey")" ;;
        2)  edit_config ;;
    esac
    exit 0
fi

# a host -> what to do with it
k=${keys[$i]}; dest=${k%|*}; port=${k#*|}
label=$dest; [ -n "$port" ] && label="$dest:$port"
haskey=${haskeys[$k]:-0}
mapfile -t a < <(ssh_args "$dest" "$port"); cmd="ssh ${a[*]}"
sftp="sftp://$dest"; [ -n "$port" ] && sftp+=":$port"

acts=("$(row "$I_SSH" 'Connect' 'in kitty')"
      "$(row "$I_FOLDER" 'Browse files' 'in Dolphin')"
      "$(row "$I_FWD" 'Forward a port…' 'reach a remote port on localhost')")
ids=(connect files forward)
if [ "$haskey" != 1 ]; then acts+=("$(row "$I_KEY" 'Install my key' 'log in without a password from now on')"); ids+=(key); fi
acts+=("$(row "$I_COPY" 'Copy ssh command' "$cmd")"); ids+=(copy)
if [ -n "${saved[$k]}" ]; then acts+=("$(row "$I_EDIT" 'Edit in SSH config')"); ids+=(edit)
else acts+=("$(row "$I_SAVE" 'Save to SSH config…' 'give it a short name')"); ids+=(save); fi

info=${detail[$k]:-$label}; ago "${ts[$k]}"; when=$REPLY
case "${online[$k]}" in 1) info+=" · online" ;; 0) info+=" · not reachable" ;; esac
j=$(printf '%s\n' "${acts[@]}" | menu "$(printf '%s' "$info" | esc)${when:+ · last used $when}" quick ${#acts[@]})
[ -n "$j" ] || exit 0
case "${ids[$j]}" in
    connect) connect ;;
    files)   setsid dolphin --new-window "$sftp" >/dev/null 2>&1 < /dev/null & ;;
    forward) forward ;;
    key)     install_key ;;
    copy)    printf '%s' "$cmd" | wl-copy && note "Copied" "$cmd" ;;
    edit)    edit_config "$dest" ;;
    save)    save_to_config ;;
esac
