# Dotfiles

My Arch Linux + Hyprland desktop: every config, script, theme setting and wallpaper,
plus an interactive script that takes a fresh Arch install to this exact setup.

**Stack:** Hyprland (Lua config) · waybar · swaync · swayosd · rofi · kitty · fish + starship ·
hyprlock / hypridle · pywal colours from the wallpaper · Breeze-Dark + WhiteSur icons + GoogleDot cursor · SF Pro

![Desktop](screenshots/desktop.png)

## Install

On a fresh Arch install (base system, a user with sudo, working network):

```bash
sudo pacman -S --needed git
git clone https://github.com/ameyodas/dotfiles.git ~/dev/personal/dotfiles
cd ~/dev/personal/dotfiles
./setup.sh
```

The script walks through each step, says what it will do and asks first. It is safe to
re-run: finished steps are skipped, and anything it replaces is moved to
`~/.dotfiles-backup/<date>/` instead of being deleted.

| Step | What it does |
|---|---|
| 1 | Checks it's Arch, you're not root, sudo and the network work |
| 2 | **Choose what to install** (see below) and your keyboard layout |
| 3 | `pacman -Syu`, base-devel, git; pacman itself: colours, parallel downloads, fast mirrors from your country |
| 4 | Packages from [`packages/pacman.txt`](packages/pacman.txt) for the desktop + your features, and the microcode for your CPU (`amd-ucode` / `intel-ucode`) |
| 5 | Builds `yay` if needed, AUR packages from [`packages/aur.txt`](packages/aur.txt) |
| 6 | Flatpak apps from [`packages/flatpak.txt`](packages/flatpak.txt) |
| 7 | Symlinks every config, script, dotfile and the wallpapers into your home |
| 8 | Theme: GTK / Qt / cursor settings, gsettings, the bar's Wi-Fi signal icons, font cache |
| 9 | Pick a wallpaper; generates the pywal palette, window-border tint and btop / yazi / Zed themes |
| 10 | System services: NetworkManager, bluetooth, power-profiles-daemon, swayosd backend; SDDM + its Glass theme; the Plymouth boot splash |
| 11 | Desktop services: waybar, swaync, swayosd, hypridle, battery alerts, Alt+Tab + your features' |
| 12 | fish as login shell, your git name / email, tmux / Neovim / yazi plugins, the workspace overview plugin, Screenshots / Recordings / Notes folders |

### Choosing features

The desktop itself (Hyprland, bar, notifications, launcher, kitty + fish, theme, wallpaper
colours, network / bluetooth / audio) is always installed. Step 2 shows the extras as a
checklist; type numbers to toggle them, Enter to continue:

| Feature | What you get |
|---|---|
| Screenshots, recording, OCR | Super+S / Print, Super+R, Super+X (OCR), Super+C (colour picker) |
| Clipboard manager | Super+V: history with preview, edit, paste, OCR, send to phone; Super+Shift+V: paste queue (copy several things, then Ctrl+V pastes them in order) |
| Clipboard actions | copy a link, colour, path, git commit, error or email and a notification offers what fits (open, QR code, copy as RGB, show commit, ask Claude, ...) |
| Ask Claude | Super+A on selected text: explain, fix, translate, shorten, reply, or ask; replace the selection with the answer (uses your `claude` sign-in) |
| Voice commands | hold Super+G, say "night light on", "next wallpaper", "open zen", "workspace three" (Hex transcribes; drastic or unsure ones ask first) |
| Wallpaper picker | Super+W: palette preview, favourites, shuffle, auto-rotate |
| Desktop system widget | CPU / memory / GPU rings on the desktop (Super+Shift+W) |
| KDE Connect | send the clipboard or files to your phone |
| Hex voice dictation | Super+D hold to talk |
| Terminal dev tools | tmux, Neovim, yazi, WezTerm (+ their plugins) |
| Zen / limusic / Windsurf | the apps behind Super+Z, Super+M and Spotlight's projects |
| Workspace overview | Super+Ctrl+↑: every workspace with live previews; drag windows between them (Hyprspace, built by `hyprpm`) |
| System sounds | notifications, volume ticks, screenshot shutter, recording, charger, USB devices, low battery, login; Ocean theme; quiet in do-not-disturb; on/off and theme in the command palette (`desk/actions/sound.sh`) |
| Deep clean | `tidy` in a terminal: one area at a time (package cache, orphans, AUR builds, unused Flatpaks, journal, crash dumps, dev caches like uv/pip/npm/Go/Cargo, browser caches, thumbnails, the biggest other caches, Docker, trash, broken links), shows the size, asks first; `--dry-run` changes nothing, ends with where your space goes (`.local/bin/tidy`) |
| Clean pacman and yay | type `yay` or `pacman -S …` as always: a short plan (what matters first: a new kernel, Hyprland; `?` lists all, `e` leaves some out), one question, one progress line, one line when it's done. Errors, package messages and real questions still show; the full output is kept in `~/.local/state/pac-view/`. AUR packages show what changed in their build files before they're built. `PAC_PLAIN=1 yay` is the normal screen (`desk/tools/pac-view.py`, `.config/yay/init.lua`) |
| Packages | one command for Arch, the AUR and Flathub (`claw`, `desk/tools/claw`), with fish abbreviations (`conf.d/abbr.fish`): `i firefox` installs, `u` updates everything (Flatpak too; `u discord` only that one, for AUR packages and Flatpaks), `r firefox` removes it and what only it needed, `s screenshot` searches names and descriptions. Written out they are `claw install`, `update`, `remove` and `search`. `i` or `s` alone opens the browser: installed ones dotted, AUR ones by popularity with out-of-date or unmaintained ones marked, and beside it the details (for Flatpaks: who publishes it, installs a month, what it can reach). Enter installs, Ctrl+X removes, Tab marks several, Ctrl+F switches the source, the last being what you installed yourself, biggest first (`r` alone opens there) |
| Docker tray | a monochrome Docker whale in the tray, only while containers run (orange dot: one is unhealthy or restarting). Right-click: containers grouped by Compose project, each with its ports to open, logs, shell, live stats, pause, restart, stop, copy name/ID; whole-project logs, restart, stop; stopped containers to start or remove; stop all, lazydocker, Docker clean-up (`desk/apps/docker-tray.py`). Works with Docker started on demand (`docker.socket`): the tray never wakes Docker itself |
| Updates icon | a quiet icon in the tray, only when updates have waited a week (`[updates] days` in `.config/desk/config.toml`) or, with an orange dot, when an update needs a restart to take effect. Click it: what's waiting (a new kernel or Hyprland first), Update now (`claw update`), Restart, Remind me tomorrow. Looks once a day, never on a metered connection, and never installs anything itself (`desk/apps/updates-tray.py`) |
| Glass look for KDE apps | Qt / KDE apps (Dolphin, Kate, Okular, …) use the **Darkly** style (`seed/.config/darklyrc`): 10px corners like the windows, translucent menus, toolbars and tab bars, a glass Dolphin sidebar and view with solid text; pictures and video stay solid. Their colours follow the wallpaper (`desk/theme/theme-qt.py`, see Notes): neutral greys, and a grey accent (selection, focus rings, checkboxes, links). Tweak it in Darkly Settings (`darkly-settings6`). GTK 3 and the tray's menus get the same glass from `seed/.config/gtk-3.0/gtk.css`; Hyprland blurs behind them all |
| Headphone handoff | Bluetooth headphones take the sound the moment they connect (playing audio moves over); when they disconnect, all media pauses so nothing carries on out of the speakers (which stay muted while the headphones are the output, so there's no blip). HDMI and docks are left alone; switch off in the command palette |
| Notification digest | after Do Not Disturb (on for a minute or more), one notification sums up what came in, by app with each app's latest title (“While you were away: 6 Slack, 2 Mail”); Open shows the notification centre. Nothing is kept on disk; switch off in the command palette |
| Shelf | drag a file to the right screen edge and a tray slides out to park it; gather more from anywhere, then drag them out (one, or all from the handle) into any app. Super+K opens it; right-click a file to open it, show it in its folder, copy it or send it to your phone. Files are only referenced, never moved |
| Downloads | when a download finishes in ~/Downloads, one quiet notification offers Open, Show in folder and Put on shelf (the tray peeks out so you see it land); files arriving together share one notification. Partial files, hidden files and files you move in yourself are ignored; switch off in the command palette |
| Night light schedule | the screen turns warm (4500 K, hyprsunset) at 19:00 and back at 07:00; switching it by hand holds until the next change-over. Times and warmth at the top of `desk/actions/night-light.sh` |
| Stay awake on calls | while any app uses the microphone (a Discord, Meet or Zoom call), the screen doesn't dim, lock, blank or suspend; the idle timers resume when the mic is let go (`mic-awake.py`, an idle inhibitor hypridle honours) |
| Auto power mode and caffeine | both pills get a fourth option, Auto, next to their usual modes. On Auto the charger decides: plugged in = Performance and caffeine Awake (locks at 15 min instead of 5); on battery = Balanced and Off; below 30% = Power saver and the screen at 60 Hz. The pill shows "Auto" with the icon of what it picked; any other mode is left alone. Settings: `[power_plan]` in `.config/desk/config.toml` (`power-plan.py`) |
| Hot corners | rest the pointer in a corner: overview (top-left), notification centre (top-right), Spotlight (bottom-left); never in fullscreen; switch off in the command palette |
| Pallas cat | its own package, [manul](https://github.com/ameyodas/manul): setup.sh clones it to `~/dev/personal/manul` and runs its `install.sh` (links `~/.local/bin/manul` and `manul.service`); this repo only wires it in (hypridle, Hyprland rules, palette and voice). A small, fat pixel Pallas cat that lives on workspace 5, on top of your windows: walks their top edges, hops between them, falls when its window closes, sits and washes its face, yawns, loafs, naps with its tail as a scarf when you're away (hypridle) and wakes with a stretch; perks up at notifications, bobs to music, its eyes follow the pointer around the screen. Hover to make it happy and see a little card with its name, mood and the weather; click to pet (three quick pets: belly up); drag to carry it, fling it and it flies, bonks off the screen edges and lands dizzy. It rides a window you move (bracing itself) and falls with a "!" when its window closes. Now and then a moth flutters in: it stalks, wiggles, pounces, and usually misses. Weather (Open-Meteo, your timezone's city or one you set): puffs up in the cold, goes under a window in rain or snow, flops flat in the heat. Say "(its name), come here" by voice: come, treat, play, nap, wake up, pet, moth. Hidden in fullscreen and while screen sharing; on/off in the command palette (`MANUL_WORKSPACE` to move a test cat). Right-click it (or "Pallas cat settings" in the palette) for its settings: live preview and moods, pet / come here / treat / nap / hide, which workspaces or follow you, energy, sleep, reactions, quiet hours, hiding in calls, size, coats (classic, winter, seasonal, wallpaper), collar, Santa hat, play chase and tricks, its name, stats and diary (`manul settings`) |
| SDDM login screen | Glass theme: same blurred wallpaper, clock and password pill as the lock screen. Untick if you use another login manager |
| Boot splash | Plymouth: the Arch logo and a spinner while booting. Adds the `plymouth` hook and `quiet splash` (GRUB is edited for you) |
| Google Drive mount | rclone at `~/drive` (off by default; needs `rclone config`). The mount itself is `~/.drive` and `~/drive` links to it: GVfs's disk monitor, which the GTK file dialog waits for, skips mounts in dot folders, so a slow Google Drive never holds up the first file dialog after boot |

Your ticks are saved (`~/.local/state/dotfiles-setup/features`) and reused on re-runs and
with `--yes`. To change them later: `./setup.sh --step 2`, then steps 4–6 and 11. Unticking a
feature turns its service off in step 11; its packages stay installed.
In the package lists, `@feature` after a package marks which feature it belongs to.

```bash
./setup.sh --dry-run    # show everything it would do, change nothing
./setup.sh --list       # list the steps
./setup.sh --step 7     # run one step (e.g. re-link after adding a config)
./setup.sh --yes        # accept every default / your saved choices without asking
```

Then reboot, pick **Hyprland** at the login screen, and press **Super+/** for every shortcut.

## Layout

```
dotfiles/
├── .config/            linked into ~/.config, one symlink per entry
│   ├── hypr/           Hyprland (hyprland.lua + modules/), hyprlock, hypridle, keybinds.json
│   ├── desk/           config.toml: the scripts' settings (night light, sounds, battery, hot corners…)
│   ├── waybar/  swaync/  swayosd/  rofi/        bar, notification centre, OSD, bar menus
│   ├── kitty/  fish/  starship.toml  tmux/  nvim/  yazi/  btop/  fastfetch/  wezterm/  zed/  …
│   ├── herdr-app/  herdr-core/   Herdr: glass layout, settings, shell (the rest is Herdr's own
│   │                   state, ignored by herdr-app/.gitignore; its theme is generated by theme-herdr.py)
│   ├── systemd/user/   user services (linked file by file)
│   └── environment.d/  session environment (GTK_THEME)
├── desk/               every script of the desktop, run as `desk NAME` (see desk/README.md):
│   ├── actions/  apps/  daemons/  bar/  menus/  theme/  tools/     by what they are
│   ├── lib/            shared code: desklib (paths, settings), theme_css (the card look), menu-lib.sh…
│   └── desk            the dispatcher: ~/.local/bin/desk (walset, tidy, snip, claw get their own names)
├── .local/share/icons/ icons the bar asks for by name (the tray's music note)
├── seed/               theme files that are copied, not linked (see below)
├── packages/           pacman.txt, aur.txt, flatpak.txt: everything the desktop needs
├── system/             installed outside your home: pacman settings (step 3), SDDM theme + config, Plymouth theme (step 10)
├── wallpapers/         the wallpapers (the picker and walset read them right here)
├── screenshots/        the picture at the top of this file
├── VERSION             the dotfiles' version (each release is also a vX.Y.Z git tag)
└── setup.sh
```

**Linked vs copied.** Almost everything is a symlink, so editing `~/.config/...` edits this
repo. The files in `seed/` (GTK `settings.ini`, `.gtkrc-2.0`, xsettingsd, `kdeglobals`, the
default cursor `index.theme`, `mimeapps.list`, the autostart entry that hides nm-applet's tray
icon) are *copied* instead: nwg-look, KDE and GTK rewrite those files by replacing them, and
apps write their own entries into `~/.config/autostart`, which would silently turn a symlink back
into a plain file. Change the theme with nwg-look, then copy the files back into `seed/` to keep them.

**Scripts.** Everything that runs (widgets, cards, menus, bar modules, services, the theme
writers) is in `desk/`, grouped by what it is, and runs as `desk NAME`: keybinds, the bar, swaync,
units and the scripts themselves never use a file path, so a script can move or be rewritten without
touching its callers. [desk/README.md](desk/README.md) lists every command, what it does and what
runs it (generated: `desk --index`); `desk --list` prints the same. `desk --check` lints them all,
and the pre-push hook runs it. Their settings are in `.config/desk/config.toml`.

**Generated, not stored.** Colours live in `~/.cache/wal/` and are regenerated from the
wallpaper by `walset` (Super+W), which also writes the window-border tint
(`desk/theme/theme-border.py`), the Qt / GTK colour scheme (`desk/theme/theme-qt.py`), the
design values every menu, card and panel reads (`desk/theme/theme-design.py` -> `~/.cache/theme/`,
also made at login) and the lock-screen wallpaper. Step 8 of the setup creates them
the first time. The bar's Wi-Fi signal and volume-level icons are a small font (`~/.local/share/fonts/WifiLevels.ttf`)
built from Tabler's Wi-Fi and speaker icons by `desk/theme/wifi-font.py`; step 7 builds it.

**Icons.** Everything outside the terminal draws its icons from [Tabler](https://tabler.io/icons)
(`ttf-tabler-icons`): the bar, notification centre, rofi menus, the island, the widgets, the lock and
login screens. Its package installs four files that all call themselves "tabler-icons" (normal,
thinner and filled), so `fontconfig/fonts.conf` keeps only the normal outline, and so does
`system/fontconfig/60-tabler-icons-regular.conf` for every other user, the login screen included
(step 10 installs it). Always name the font on an icon (`font_family='tabler-icons'`): SF Pro has
its own symbols at many of the same codepoints and wins otherwise. Look an icon up on tabler.io/icons
and copy its glyph. Terminals, tmux, the prompt and yazi keep the Nerd Font.

**Different username?** Nothing to change: every config uses `~`, `$HOME`, `%h` or paths
relative to its own file.

## What's in the desktop

| Keys | |
|---|---|
| Super+Space | Spotlight. Nothing typed: your pinned apps as a row of icons (Ctrl+1-9; pin or unpin from an app's options), recent picks (Delete removes one, Clear beside the heading empties it), then all apps A to Z. Typing: one list of apps (an open one says "Switch to"), files and actions, ranked by what you pick; `=` calculator (qalc), `>` actions (set-once settings and the cat's commands sit behind "Settings…" and the cat's own entry; typing still finds them), `!` a shell command in a floating terminal, `~` or `/` browse folders (Tab completes), `?` ask Claude, `@` search a site (`@yt`, `@gh`, `@w`, `@maps`, `@r`, `@aw`, `@aur`; `@` and a space: the web only), `#` projects, `ssh ` hosts (each prefix becomes a chip in the box; Backspace on an empty box leaves it), and a DuckDuckGo row (first when nothing here matches well) with DuckDuckGo's or Wikipedia's answer, a picture and suggestions; Ctrl+Enter on it goes to the first result, Shift+Enter asks Claude instead. A preview on the right (images, video, PDF, text, folders; Shift+Space makes it big) with what you can do with the row at its foot (the same list as Tab or a right-click); Esc clears then closes |
| Super+. | characters: emoji (with a remembered skin tone), kaomoji (`desk/apps/chars/kaomoji.tsv`, add your own), symbols (arrows, maths, currency, typography, keyboard keys, Greek, marks, box drawing) and any Unicode character by name; recent first, type to search; Enter puts it into the app you were in (pasted, so Slack and other Chromium apps take emoji; your clipboard comes back), Shift+Enter copies |
| Super+; | snippets, shorthands, generators and transforms, typed into whatever window is focused (so they work over SSH, in containers and web consoles too). A card like the clipboard's: the list on the left, on the right exactly what will be typed (Ctrl+E edits it first). Groups across the top, Ctrl+Tab switches. **Snippets**: saved texts with placeholders (`{date}` 21/12/2026, `{time}` 1:09 AM, `{clip}`, `{branch}`, `{cursor}` where the cursor ends up…) in `.config/hypr/snippets.toml`, private ones in the git-ignored `snippets.local.toml`. **Shorthands**: the fish abbreviations (`gs` → `git status -sb`…), one list for both. **Generators**: UUID v4/v7, ULID, Nano ID, secret keys, hex tokens, passwords, Fernet keys, timestamps, a free port, local IP, lorem ipsum, a command's output (a box in the card: Enter runs it, Enter again pastes); secrets are hidden until you reveal them, Ctrl+R makes a new value, and they stay out of clipboard history. **Transforms**: the clipboard, or the text selected in your app (Ctrl+L; pasting replaces the selection), reshaped, each row showing its result live: case (upper, title, camel, snake, kebab, slug…), lines (trim, one line, sort, unique…), encodings (base64, URL, HTML, JSON string, hex), JSON pretty / one line / sorted, JWT decode with its dates, Unix time ↔ dd/mm/yyyy, a URL's query, MD5 / SHA-1 / SHA-256, reply quote, code block, links without tracking parameters, plain ASCII, and every link or email pulled out. Enter pastes, Shift+Enter copies, Ctrl+Shift+E opens the file |
| Super+Enter / Super+` | terminal, opened in the folder you're working in (the focused terminal's, including tmux and nvim, or the project open in Windsurf / VS Code; else home) / drop-down terminal |
| Super+arrows / Super+Ctrl+←→ | focus windows / previous or next workspace |
| 3-finger swipe ←→ | previous / next workspace (touchpad) |
| Super+Ctrl+↑ | workspace overview: all workspaces with previews. ←/→ pick one, Shift+←/→ take the window along, 1–0 jump, Enter / Esc close; drag a window onto another workspace to move it |
| Super+F / Super+Shift+F | maximize (keeps the bar) / true fullscreen (an icon on the bar while any window is; click it to restore them) |
| Super+Shift+Esc | system monitor (btop) drop-down |
| Super+V | clipboard manager (history, preview, edit, paste, OCR, send to phone); Ctrl+P pins an entry to the top, where Clear all and the history limit never reach it |
| Super+Shift+V | paste queue: everything you copy next joins it, then each Ctrl+V pastes the next one, in order (a count shows on the bar; click it or press Super+Shift+V again to cancel). In Super+V, Ctrl+Space or Ctrl+click marks entries and Enter queues them; right-click a multi-line entry to queue each line |
| Super+A | Ask Claude about the selected text (Ctrl+1-5 actions, Enter asks, Ctrl+R replaces the selection, Esc closes) |
| Super+G (hold) | voice command: speak while holding, let go to run it |
| Super+S or Print / Super+Shift+S or Shift+Print | screenshot of a region (drag) or a window (click it) / the whole monitor (clipboard + Pictures, annotate) |
| Super+R | screen recording; click the red REC pill to stop |
| Super+X / Super+C | copy text from screen (OCR) / colour picker |
| Super+I | quick note to your Notes inbox; Enter on an empty box browses all notes |
| Super+W | wallpaper picker: 16:9 cards, palette preview, favourites, shuffle, auto-rotate; Enter recolours the whole desktop |
| Super+Shift+W | show / hide the desktop system widget (drag it when unlocked; minimize to a pill) |
| Super+H / Super+Shift+H | hide a window / bring hidden windows back (count shows on the bar) |
| Super+Tab / Alt+Tab | back to the last workspace / window switcher |
| Super+Z / Super+M / Super+E | Zen / music / Dolphin |
| Super+N | notification centre: Wi-Fi, Bluetooth, night light, phone, volume + brightness sliders |
| Super+Q | close the window |
| Ctrl+Q / Ctrl+Shift+Q | quit the app; Ctrl+Q asks first when that will close more than one window (and offers to close only the focused one), Ctrl+Shift+Q never asks (terminals keep both keys) |
| Super+Esc / Super+L | power menu / lock |
| Super+D, Super+Shift+D | Hex dictation (hold to talk, paste last) |
| Super+/ | every shortcut. The layout: Super+key does a thing, Super+Shift+same key is its bigger or opposite version, Super+Ctrl is workspaces |
| Click the Wi-Fi pill | Wi-Fi menu: nearby networks (connect; new ones ask for the password), disconnect, forget, copy IP, hidden network, Wi-Fi on/off, VPNs, network settings. Right-click: network settings. Its icon shows signal strength |

The bar's right side is four islands: connections (Wi-Fi, Bluetooth), power (battery, power mode,
caffeine), levels (brightness, volume) and apps (tray, notifications), then the power button. The
tray icons hide behind a small `‹`; hover it and they slide out. When an icon appears there, they
slide out by themselves for 4 seconds (`desk/lib/tray-reveal.c`, a small waybar plugin built by
`desk tray-reveal`; `seconds` is in waybar's config). The old one-pill-per-module bar is in
git tag `v1.5.0` (`git checkout v1.5.0 -- .config/waybar`).

Every bar item follows one rule: click does the main thing or opens a quick menu, right-click opens
the full settings, scroll changes a level; hover for a short tooltip that ends with a dim line of
these hints.

| Item | Click | Right-click | Scroll | Middle-click |
|---|---|---|---|---|
| Wi-Fi | networks menu | connections | | |
| Bluetooth | devices menu (`desk/menus/bluetooth.sh`): connect / disconnect, battery, off | KDE Bluetooth settings | | |
| Battery | time left | | | |
| Power mode | next mode | | up: more power, down: less | |
| Caffeine | next mode | off | | |
| Brightness | night light | night light | brightness | |
| Volume | mute | sound menu (`desk/menus/audio.sh`): output, microphone, settings | volume | |
| Notifications | centre | Do Not Disturb | | clear all |
| Clock | the date as well | the whole year | month | back to today |
| Window title (app icon, title, dimmed app name) | window menu (float, pin, move, hide, close) | | | close the window |
| Power button | power menu | lock | | |

Also: an amber bar pill only when CPU / memory / temperature run hot or a disk is nearly full (click: tidy), a privacy pill only while an app
uses the camera (green), screen share (blue) or microphone (red-orange; click mutes it), naming the app, a calendar on the clock, low-battery alerts, volume/brightness/Caps Lock pop-ups, a "done" notification for long
terminal commands, mouse back/forward buttons in every app, battery and media on the lock screen.

## Notes

- Num Lock: when the desktop presses keys for you (pasting from the clipboard card, snippets or the character
  picker, the mouse's back/forward buttons, Ctrl+Q), Hyprland tells the app Num Lock is off and never says
  otherwise, so the number pad typed arrows until you toggled Num Lock. `desk relock` runs right after and
  steps the keyboard to its next layout and back, which makes Hyprland send the real state; that's why
  hyprland.lua lists a single layout twice (`us,us`, identical copies).
- Motion: no bounce anywhere. Opening takes 300 ms with a quick start and a soft landing ("arrive"),
  closing 200 ms, picking up speed as it goes ("leave"); moving and resizing use the calm "glide"
  (all in `hypr/modules/animations.lua`, Material 3 curves). Windows slide from the nearest edge, cards
  and menus rise from the bottom, edge panels (notifications, shelf) come from their edge; hover and
  state changes take 150 ms everywhere.
- Menus pick a row on a single click. Short menus (Wi-Fi, Bluetooth, sound, window, power, phone)
  have no search box; long lists you type into (notes, palette, Spotlight) keep it.
- Notifications follow one style: an app name per feature in plain words, always an icon, no emoji
  in titles, sentence case; confirmations (copied, saved, toggled) last 2.5 s and replace the last
  one of their kind (`-h string:x-canonical-private-synchronous:<kind>`); critical ones stay.
- Launcher-like tools are cards, not windows: Spotlight, characters, projects, clipboard (Super+V), snippets (Super+;),
  wallpapers (Super+W), Ask Claude (Super+A) and the keyboard window (Super+/) are overlay layers made by
  `desk/lib/theme_css.LayerCard`: the same frame, place, motion and click-outside-closes.
- Every menu and card behaves the same: its key (or bar pill) again closes it; Esc clears the
  search, then goes back, then closes; Enter is the main action, Ctrl+Enter the alternative,
  Shift+Enter copies; right-click or the Menu key shows the options (`theme_css.popover_menu`);
  a click outside closes it (rofi too: Spotlight puts a click-catcher under an open rofi menu);
  search is fuzzy; footers read "Enter open  ·  Esc close"; what can't be undone (shut down,
  restart, log out, closing a window, forgetting a network, deleting a note) asks once more with
  the action in red or Cancel (`confirm` in `desk/lib/menu-lib.sh`), and Clear all / removing
  a wallpaper need a second press.
- One set of design values for every menu, card and panel: `desk/theme/theme-design.py` (TOKENS:
  glass and border alphas, the 18 / 12 / 8 corner scale, fonts and sizes, the 680 search and 440
  quick widths, where cards sit, the one amber and red). On each wallpaper change `walset` runs it
  and it writes them tinted by the wallpaper to `~/.cache/theme/` (rofi variables, GTK 4 and GTK 3
  stylesheets) plus the Alt+Tab theme. rofi (`rofi/theme.rasi`), the GTK widgets
  (`desk/lib/theme_css.py`), waybar, swaync and app menus read them. Menus opened from a bar
  pill drop down under it (`MENU_FROM_BAR=1`, `desk/lib/menu-lib.sh`); the rest sit where
  Spotlight does.
- Hyprland reads `hypr/hyprland.lua` and `hypr/modules/*.lua` (0.57's Lua config). The old hyprlang
  `.conf` files are gone; they're in the git history before v1.12.0.
- tmux plugins aren't stored here; step 12 installs TPM, which fetches them.
- Qt / KDE and GTK colours follow the wallpaper: `desk/theme/theme-qt.py` (run by `walset` through
  `theme-border.py`) writes the colour scheme `~/.local/share/color-schemes/Wal.colors` and applies it with
  `plasma-apply-colorscheme`, which updates `~/.config/kdeglobals` and repaints open Qt apps; KDE's
  `gtkconfig` (kded6) then rewrites `gtk-3.0/colors.css` and `gtk-4.0/colors.css` from it (GTK 3 apps
  update live, GTK 4 apps on restart). Surfaces are dark greys faintly tinted by the wallpaper, text is
  the wallpaper's foreground; the accent (selection, focus rings, checkboxes, sliders, links) is a
  neutral grey. `ACCENT = "border"` in the script switches it to the window-border tint instead.
  GTK 3's selected rows are blended into the list like Darkly's instead of filled solid
  (`seed/.config/gtk-3.0/gtk.css`). The colours in `seed/` are only the fallback before it runs.
  That kded sync also copies KWin's titlebar buttons into GTK's settings each time kded6 starts
  (KDE apps such as Dolphin start it in the background). setup.sh empties KWin's button lists in
  `~/.config/kwinrc` (`kwriteconfig6`, only those two keys), so kded itself writes "no buttons" and Zen and
  Electron apps stay without min/max/close. It also writes its own font spelling, which
  `desk/theme/gtk-keep.py` (started by theme-qt.py) puts back to SF Pro Text 10.
- **mpv** (`.config/mpv`): uosc controls that appear only near the pointer (thin seek line, seek
  thumbnails from thumbfast, right-click menu, Tab hides/shows them), the desktop's font for on-screen
  text and subtitles, no window border of its own, and it resumes where you stopped. The controls'
  colours follow the wallpaper: `desk/theme/theme-mpv.py` (run through `theme-border.py`) writes
  `~/.cache/wal/colors-mpv.conf`, which `mpv.conf` includes, so each newly opened mpv uses them.
- btop's colours follow the wallpaper: `desk/theme/theme-btop.py` (run by `walset` through
  `theme-border.py`) writes `btop/themes/wal.theme`, which is git-ignored because it's generated.
- **Zed** is riced like the rest: glass like kitty (Hyprland's blur shows through), Hack Nerd Font for code and
  SF Pro for the UI, Vim keys with relative line numbers, and clean chrome (tabs, status bar and git gutter stay;
  breadcrumbs, toolbar buttons and sign-in go). Its colours follow the wallpaper: `desk/theme/theme-zed.py` (run
  through `theme-border.py`) writes the "Wal" theme to `zed/themes/wal.json` (git-ignored), in Neovim's colours,
  and open windows recolour live. Settings: `.config/zed/settings.json`.
- **fish shorthands** (`.config/fish/conf.d/abbr.fish`): `gs` `gc` `gp` `gl` `gd` `gco` `glo` … for git,
  `dc` `dcu` `dcd` `dcl` `dps` `dex` for docker, `k` for kubectl. Each expands into the full command when you
  press Space, so history keeps real commands. `abbr` lists them; Super+; offers the same list in any window.
- **lazygit** (`lg`) and **lazydocker** (`lzd`): full-screen git and Docker, in the wallpaper's colours like
  yazi: `desk/theme/theme-lazy.py` (run through `theme-border.py`) writes lazygit's theme to
  `~/.cache/theme/lazygit.yml` (fish's `LG_CONFIG_FILE` adds it to `.config/lazygit/config.yml`) and
  lazydocker's whole `~/.config/lazydocker/config.yml`.
- **tmux** uses the terminal's 16 colours, so it follows the wallpaper like kitty; quiet status line
  (session, windows, what's running, CPU, battery).
- **fzf, bat and man pages** use the terminal's 16 colours too (fish sets `FZF_DEFAULT_OPTS`, `BAT_THEME=ansi`,
  and `MANPAGER` shows man pages through bat).
- **CI notifications:** after a successful `git push` (or `gp`), `desk ci-watch` waits in the background for
  the pushed commit's GitHub Actions runs and sends one notification, "CI passed" or "CI failed: <workflow>",
  with Open. Repos without CI stay silent (`.config/fish/conf.d/ci-notify.fish`; needs `gh` signed in).
- **yazi** (`.config/yazi`; `y` in fish opens it, and quitting with `q` leaves the shell in the folder
  you were in, `Q` doesn't): three panes in one thin rounded frame with a wide preview (`T` gives the
  preview the full width), a small dot beside files git sees as changed and the branch on the status
  line. Its colours follow the wallpaper: `desk/theme/theme-yazi.py` (run through `theme-border.py`) writes
  the git-ignored `yazi/flavors/wal.yazi/flavor.toml`, with the window-border tint as the accent; each
  newly opened yazi uses it. Plugins are listed in `yazi/package.toml` and fetched by `ya pkg install`
  (step 12); `plugins/githead.yazi` is this repo's own. Keys beyond the defaults (`keymap.toml`):
  `l` enters a folder or opens a file · `p` pastes into the folder under the cursor · `b b` bookmarks a
  folder, `'` jumps to one · `C` compresses the selection (ouch) · `M` mounts / ejects drives ·
  Ctrl+N drags the selection out to another app (ripdrag). Built in: `z` / `Z` fzf / zoxide jumps,
  `gt` the trash (restore from there), `cc` copies the path, `J` / `K` scroll the preview, Markdown
  previews through glow and audio / video details through mediainfo. F1 lists every key.
- Apps open on fixed workspaces (music 10, Discord 9, Slack 8, Zen 7, Firefox 6, Claude 2): one line per
  app in `hypr/modules/workspaces.lua`, which also says how to make one open without switching to it.
  Each line takes the Flatpak app ID too (`app.zen_browser.zen`), since Flatpak apps name their windows by it.
- Neovim's colours follow the wallpaper too: `nvim/lua/plugins/colorscheme.lua` gives tokyonight a
  palette built from `~/.cache/wal/colors.json`, and open Neovims recolour when it changes.
- The wallpaper picker runs in the background too (`wallpaper-picker.service`); auto-rotate is
  `wallpaper-rotate.timer`, whose interval the picker writes to a local drop-in.
- Ask Claude (`ask-claude.service`, Super+A) runs the same way, so it opens at once; clip-actions and
  the clipboard manager start their own one-off card with the text they hand over.
- The character picker (`desk/apps/char-picker.py`, `char-picker.service`, Super+.) too; kaomoji
  need a Japanese font (`noto-fonts-cjk`).
- Everything that puts text into another app (the character picker, snippets, the clipboard
  manager's paste, Ask Claude's Replace) pastes through `desk/actions/paste.sh`: Hyprland presses
  Ctrl+V (Ctrl+Shift+V in terminals) with the real keyboard's keys, and the clipboard gets back what
  it had. Not `wtype`: its virtual keyboard's Ctrl+V reaches Windsurf / VS Code as Ctrl+Escape, and
  Chromium apps drop emoji typed through it.
- Spotlight lives in its own repo, [ameyodas/spotlight](https://github.com/ameyodas/spotlight)
  (`~/dev/personal/spotlight`; setup.sh clones it and runs its `install.sh`, which links
  `~/.local/bin/spotlight` and `spotlight.service` into that checkout). It is resident GTK too:
  Super+Space runs `~/.local/bin/spotlight`, which only tells the running one over
  `$XDG_RUNTIME_DIR/spotlight.sock`. From this repo it uses the shared card look
  (`desk/lib/theme_css.py`), the command palette for its actions (`desk/menus/palette.py`),
  Ask Claude, the rofi menu style for SSH prompts, and its Hyprland rules (`spotlight` layer,
  `spotlight-shell` window). Its settings (Windsurf for projects, Dolphin for folders):
  `.config/spotlight/config.toml`; every key is in that repo's `config.example.toml`.
- Pushes from this repo are checked for your private details: `.githooks/pre-push` (enabled by
  setup.sh) stops a push whose commits add any value from the gitignored
  `.config/hypr/snippets.local.toml` (email, phone…), without printing it. `git push --no-verify`
  skips it once.
- nm-applet's tray icon is hidden (`seed/.config/autostart/nm-applet.desktop`): the waybar Wi-Fi
  pill has its menu (`desk/menus/wifi.sh`). To get the tray icon back, delete
  `~/.config/autostart/nm-applet.desktop`. Networks that need more than a password (802.1X)
  are set up in network settings.
- **Login screen** (`system/sddm/glass`): SDDM can't read your home, so `walset` runs
  `desk/theme/theme-login.sh`, which copies the wallpaper and the apps' accent (grey, from theme-qt.py) to
  `/var/lib/dotfiles-login/` (made yours by step 10); the theme reads it through `theme.conf.user`. It fades
  in from black, keeps the password field on the primary monitor, and shows the session picker only
  when the mouse is in the bottom-left corner. After editing `Main.qml`, reinstall it with
  `sudo install -m 644 system/sddm/glass/Main.qml /usr/share/sddm/themes/glass/`. Preview it without
  logging out: `sddm-greeter-qt6 --test-mode --theme /usr/share/sddm/themes/glass`.
- **Boot splash** (`system/plymouth/glass`): baked into the initramfs, so after editing it re-run
  `sudo cp -r system/plymouth/glass /usr/share/plymouth/themes/ && sudo plymouth-set-default-theme -R glass`.
- **pacman** (`system/pacman`): colours, 10 downloads at once, the mirror list refreshed weekly from fast
  mirrors in one country (`reflector.conf`; step 3 asks for yours), and a line after an update that needs a restart or
  left config files to merge, also with plain `sudo pacman`. Root reads these, so they're copies in `/etc`:
  after editing one, run `sudo system/pacman/install.sh` (`desk --check` tells you when a copy is old).
  `/etc/pacman.conf` only gets one `Include` line; the files as they were are beside them as `*.before-dotfiles`.
  AUR builds use every CPU thread and make no `-debug` packages (`.config/pacman/makepkg.conf`).
- **Workspace overview** (`hypr/modules/overview.lua`): Hyprspace is compiled against your Hyprland; after a
  Hyprland update run `hyprpm update`, or the overview key just shows a hint.
- Not included on purpose: `~/.ssh`, rclone/gh credentials, browser profiles, app caches.
  `rclone.service` (Google Drive mount) is included but stays off until you run `rclone config`.
