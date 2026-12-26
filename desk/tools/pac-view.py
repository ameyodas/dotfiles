#!/usr/bin/env python3
"""The clean screen pacman, makepkg and yay run behind: a short plan, one question, one progress line.

  desk pac-view sudo pacman ARGS   run it through sudo and show the clean screen
  desk pac-view makepkg ARGS       build an AUR package on one line
  desk pac-view plan FILE          the update plan yay's init.lua asks with (answer is written to FILE)
  desk pac-view review FILE DIR    what's new in an AUR package's build files, before it's built (same)

fish's `pacman` function and yay (sudo_bin / makepkg_bin in .config/yay/init.lua) call it. pacman still
does everything: it gets the same arguments and asks its own questions. This only reads what it prints.
Shown as they come: errors, warnings, messages from packages, and any question other than "Proceed?".
The full output is in ~/.local/state/pac-view/ (the last 40 runs). PAC_PLAIN=1 turns the clean screen off.
"""
import glob
import os
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "pac-view")
HOOK = "/etc/pacman.d/hooks/zz-after-update.hook"   # says itself when config files need merging
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

# worth naming in the plan, and what has to happen before the new version is really in use
REBOOT = re.compile(r"linux(-lts|-zen|-hardened)?|nvidia(-open|-lts|-dkms|-open-dkms|-utils)?|(amd|intel)-ucode|systemd|glibc")
RELOGIN = re.compile(r"hyprland|aquamarine|mesa|sddm|pipewire|wireplumber")


def sgr(code):
    return lambda s: f"\033[{code}m{s}\033[0m"


bold, dim, red, green, yellow, blue, cyan = (sgr(c) for c in ("1", "2", "31", "32", "33", "34", "36"))
ANSI = re.compile(r"\033\[[0-9;?]*[A-Za-z]")
QUESTION = re.compile(r"(\[[Yy]/[Nn]\]|\(default=\S+\):|\):|\?) ?$")


def width():
    return max(40, min(100, shutil.get_terminal_size((80, 24)).columns))


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def took(seconds):
    s = int(seconds)
    return f"{s}s" if s < 60 else f"{s // 60}m {s % 60:02d}s"


def human(size):
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def tty_line():
    """What the user types, from the terminal itself (stdin may be a pipe)."""
    try:
        with open("/dev/tty") as t:
            line = t.readline()
        return line.strip() if line else None       # None: Ctrl+D
    except OSError:
        return None


# ── the plan ────────────────────────────────────────────────────────────────
def new_version(old, new):
    """The new version with the part that changed in green."""
    if not old:
        return green(new)
    i = len(os.path.commonprefix([old, new]))
    while i and new[i - 1].isalnum():       # whole numbers, not half of one
        i -= 1
    return dim(new[:i]) + green(new[i:])


def after(name):
    return "reboot after" if REBOOT.fullmatch(name) else "log in again after" if RELOGIN.fullmatch(name) else ""


def rows(items):
    """items: (name, old version, new version, note)"""
    nw = min(28, max(len(i[0]) for i in items))
    ow = min(20, max(len(i[1]) for i in items))
    vw = min(24, max(len(i[2]) for i in items))
    for name, old, new, note in items:
        line = f"  {name:<{nw}}  "
        if note == "removed":
            print(line + dim(f"{old:<{ow}}") + "  " + red("removed"))
            continue
        if old:
            line += dim(f"{old:>{ow}} → ")
        elif ow:
            line += " " * (ow + 3)
        pad = " " * max(0, vw - len(new))
        print((line + new_version(old, new) + (f"{pad}   {dim(note)}" if note else "")).rstrip())


def show_plan(title, facts, items, everything=False):
    """The heading and the packages that matter; the rest is a count unless `everything`."""
    print(f"\n  {bold(title)}   {dim(' · '.join(f for f in facts if f))}\n")
    shown = items
    if not everything and len(items) > 8:
        shown = [i for i in items if i[3]][:12] or items[:5]
    if shown:
        rows(shown)
    left = len(items) - len(shown)
    if left:
        print(dim(f"  + {left} more"))
    print()
    return left


def ask_plan(question, title, facts, items, extra=""):
    """True / False, or "exclude" when that's offered (extra) and picked."""
    left = show_plan(title, facts, items)
    while True:
        hint = "  ".join(h for h in ("? lists all" if left else "", extra) if h)
        sys.stdout.write(f"  {question} {dim('[Y/n]')}{dim('   ' + hint) if hint else ''} ")
        sys.stdout.flush()
        a = tty_line()
        if a is None:
            print()
            return False
        a = a.lower()
        if a == "?":
            left = show_plan(title, facts, items, everything=True)
        elif a in ("e", "exclude") and extra:
            return "exclude"
        elif a in ("", "y", "yes"):
            return True
        elif a in ("n", "no"):
            return False


def plan_file(path):
    """yay's upgrades (name, repo, old, new per line) -> yes / no / exclude, written back to the file."""
    if not sys.stdout.isatty() or no_questions():
        with open(path, "w") as f:
            f.write("exclude")          # yay's own menu, which --noconfirm answers itself
        return 0
    items, aur, repo = [], 0, []
    with open(path) as f:
        for line in f:
            name, src, old, new = line.rstrip("\n").split("\t")
            is_aur = src in ("aur", "devel")
            aur += is_aur
            if not is_aur:
                repo.append(name)
            items.append((name, old, new, after(name) or ("AUR" if is_aur else "")))
    size = download_size() if repo else 0
    items.sort(key=lambda i: (not after(i[0]), i[3] != "AUR", i[0]))
    facts = [plural(len(repo), "package") if repo else "", f"{aur} AUR" if aur else "", human(size) if size else ""]
    try:
        answer = ask_plan("Update now?", "Updates", facts, items, "e leaves some out")
    except KeyboardInterrupt:
        print()
        answer = False
    with open(path, "w") as f:
        f.write({True: "yes", False: "no"}.get(answer, answer))
    return 0


def no_questions():
    """yay was started with --noconfirm: init.lua isn't told, so look at the yay that called."""
    pid = os.getppid()
    for _ in range(4):
        try:
            with open(f"/proc/{pid}/cmdline") as f:
                argv = f.read().split("\0")
            if os.path.basename(argv[0]) == "yay":
                return "--noconfirm" in argv
            with open(f"/proc/{pid}/stat") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return False


# ── the review of an AUR package ─────────────────────────────────────────────
SEEN = "AUR_SEEN"       # yay's own mark for "reviewed up to here", so reviews done before this count


def git(folder, *args):
    r = subprocess.run(["git", "-C", folder, "--no-pager", *args], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


def installed_commit(folder):
    """The commit the installed version was built from: the start of the first review with this tool."""
    def fields(info):
        f = dict(re.findall(r"^\s*(epoch|pkgver|pkgrel) = (\S+)", info, re.M))
        return (f"{f['epoch']}:" if "epoch" in f else "") + f"{f.get('pkgver')}-{f.get('pkgrel')}"
    names = re.findall(r"^pkgname = (\S+)", git(folder, "show", "HEAD:.SRCINFO") or "", re.M)
    out = subprocess.run(["pacman", "-Q", "--", *names], capture_output=True, text=True).stdout.split() if names else []
    if len(out) < 2:
        return None
    for commit in (git(folder, "log", "-n", "60", "--format=%H", "--", ".SRCINFO") or "").split():
        if fields(git(folder, "show", f"{commit}:.SRCINFO") or "") == out[1]:
            return commit
    return None


def review_text(folder):
    """(what to read, a word about it). Text is empty when nothing changed since the last review."""
    head, since = git(folder, "rev-parse", "HEAD"), "you last looked"
    seen = git(folder, "rev-parse", "-q", "--verify", SEEN)
    if not seen:
        seen, since = installed_commit(folder), "the version you have"
    if seen and head and seen.strip() == head.strip():
        return "", f"no changes since {since}"
    diff = git(folder, "diff", "--no-color", "--no-ext-diff", "-U1", seen.strip(), "HEAD", "--", ".", ":(exclude).SRCINFO") if seen else None
    if diff is not None:
        out = []
        for ln in diff.splitlines():
            if ln.startswith("diff --git "):
                out += ["", "  " + bold(ln.split(" b/")[-1])]
                header = True
            elif not header and ln.startswith("\\"):
                continue                    # "No newline at end of file"
            elif ln.startswith("@@"):
                if not header:
                    out.append(dim("    …"))
                header = False
            elif header:                    # index, ---, +++; say so when a file is new, gone or can't be shown
                if ln.startswith(("new file", "deleted file", "Binary files", "rename", "old mode", "new mode")):
                    out.append(dim(f"    {ln}"))
            else:
                paint = green if ln[0] == "+" else red if ln[0] == "-" else dim
                out.append(f"    {paint(ln)}")
        return "\n".join(out), f"changed since {since}"
    out = []
    names = (git(folder, "ls-files") or "PKGBUILD").splitlines()
    for name in sorted(names, key=lambda n: (n != "PKGBUILD", not n.endswith(".install"), n)):
        if name in (".SRCINFO", ".gitignore"):
            continue
        with open(os.path.join(folder, name), "rb") as f:
            data = f.read()
        out += ["", "  " + bold(name)]
        if b"\0" in data:
            out.append(dim(f"    not text, {human(len(data))}"))
        else:
            out += [f"    {dim(ln) if ln.lstrip().startswith('#') else ln}" for ln in data.decode("utf-8", "replace").splitlines()]
    return "\n".join(out), "new to you: read what it does"


def review(path, folder):
    """Show it, ask, and write yes / no to the file. init.lua stops the build on anything but yes."""
    name, quiet = os.path.basename(folder.rstrip("/")), no_questions()
    text, about = review_text(folder)
    text = "".join(c if c in "\n\t\033" or c.isprintable() else "?" for c in text)
    print(f"\n  {bold(name)}   {dim(about)}")
    if text:
        lines = text + "\n"
        if sys.stdout.isatty() and not quiet and lines.count("\n") > shutil.get_terminal_size((80, 24)).lines - 5:
            subprocess.run(["less", "-R", "--prompt=  q when you have read it"], input=lines, text=True)
        else:
            print(lines)
    answer = "yes"
    if not quiet and (text or not os.environ.get("PAC_CONFIRMED")):
        a = "?"
        while a is not None and a.lower() not in ("", "y", "yes", "n", "no"):       # a stray q from less, say
            sys.stdout.write(f"  Build it? {dim('[Y/n]')} ")
            sys.stdout.flush()
            try:
                a = tty_line()
            except KeyboardInterrupt:
                a = None
        if a is None:
            print()
        answer = "yes" if a is not None and a.lower() in ("", "y", "yes") else "no"
    if answer == "yes":
        git(folder, "update-ref", SEEN, "HEAD")
    with open(path, "w") as f:
        f.write(answer)
    return 0


def download_size():
    conf = os.environ.get("PAC_CONF", "/etc/pacman.conf")
    try:
        out = subprocess.run(["pacman", "--config", conf, "-Su", "--print", "--print-format", "%s"], text=True,
                             capture_output=True, timeout=15, stdin=subprocess.DEVNULL).stdout
        return sum(int(x) for x in out.split() if x.isdigit())
    except (OSError, subprocess.SubprocessError):
        return 0


# ── running something behind one line ───────────────────────────────────────
class View:
    """Runs a command, hands every line it prints to a handler, and keeps one status line at the bottom."""

    def __init__(self, argv, kind, env=None):
        self.argv, self.kind = argv, kind
        self.env = {**os.environ, "LC_MESSAGES": "C", "LANGUAGE": "C", **(env or {})}
        if self.env.get("LC_ALL"):                     # it would win over LC_MESSAGES
            self.env["LC_ALL"] = "C.UTF-8"
        self.status = ""            # nothing is drawn while this is empty (sudo may be asking)
        self.done = self.total = 0
        self.start, self.frame = time.time(), 0
        self.asking = self.stopped = False
        self.echo = None            # pacman prints a piped answer back: not worth a line
        os.makedirs(STATE, exist_ok=True)
        for old in sorted(glob.glob(f"{STATE}/*.log"))[:-39]:
            os.remove(old)
        self.log_path = f"{STATE}/{time.strftime('%Y-%m-%d_%H-%M-%S')}-{kind}-{os.getpid()}.log"
        self.log = open(self.log_path, "w", errors="replace")
        self.log.write("$ " + " ".join(argv) + "\n")

    def draw(self):
        if not self.status:
            return
        self.frame += 1
        w = width() - 4
        if self.total:
            size = 24
            fill = round(size * min(1, self.done / self.total))
            bar = blue("━" * fill) + dim("─" * (size - fill)) + f"  {self.done:>{len(str(self.total))}}/{self.total}"
            used = size + 3 + 2 * len(str(self.total))
            head, _, tail = self.status.partition("  ")
            room = w - used - len(head) - 5
            text = f"{head}  {bar}  {dim(tail[:max(0, room)])}"
        else:
            since = time.time() - self.start
            clock = f"  {took(since)}" if since > 3 else ""
            text = f"{blue(SPIN[self.frame % len(SPIN)])} {self.status[:w - len(clock) - 2]}{dim(clock)}"
        sys.stdout.write(f"\r\033[K  {text}")
        sys.stdout.flush()

    def clear(self):
        if self.status:
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()

    def say(self, text):
        self.clear()
        print(f"  {text}")

    def line(self, text, err):          # a full line of output
        raise NotImplementedError

    def question(self, text):           # the command waits for an answer: what to send it
        raise NotImplementedError

    def run(self):
        signal.signal(signal.SIGINT, self.interrupt)    # Ctrl+C goes to the command too; wait for it to stop
        try:
            p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
        except OSError as e:
            print(f"  {red('✗')} {e}")
            return 127
        sys.stdout.write("\033[?25l")
        try:
            self.pump(p)
        finally:
            self.clear()
            sys.stdout.write("\033[?25h")
            sys.stdout.flush()
            self.log.close()
        return p.wait()

    def interrupt(self, *_):
        self.stopped = True
        if self.asking:
            raise KeyboardInterrupt

    def pump(self, p):
        sel = selectors.DefaultSelector()
        buf = {}
        for pipe, err in ((p.stdout, False), (p.stderr, True)):
            os.set_blocking(pipe.fileno(), False)
            sel.register(pipe, selectors.EVENT_READ, err)
            buf[err] = ""
        settle = False                  # a question is up: give the rest of its text a moment to arrive
        while sel.get_map():
            ready = sel.select(0.08 if settle else 0.1)
            for key, _ in ready:
                data = os.read(key.fd, 65536)
                if not data:
                    sel.unregister(key.fileobj)
                    if buf[key.data].strip():
                        self.feed(buf[key.data], key.data)
                    buf[key.data] = ""
                    continue
                text = buf[key.data] + data.decode("utf-8", "replace")
                *full, buf[key.data] = re.split(r"[\r\n]", text)
                for ln in full:
                    self.feed(ln, key.data)
            # a question has no newline and leaves the command waiting
            asked = [e for e in (True, False) if QUESTION.search(ANSI.sub("", buf[e]))]
            if asked and (ready or not settle):
                settle = True
                continue
            settle = False
            if asked and False not in asked and buf[False].strip():
                self.feed(buf[False], False)        # the last choices of a list come without a newline
                buf[False] = ""
            for err in asked:
                if buf[err]:
                    q, buf[err] = ANSI.sub("", buf[err]).strip(), ""
                    self.log.write(q + "\n")
                    self.answer(p, q)
            self.draw()

    def feed(self, text, err):
        text = ANSI.sub("", text).rstrip()
        self.log.write(text + "\n")
        if self.echo is not None and text.strip() == self.echo:
            self.echo = None
            return
        self.line(text, err)

    def answer(self, p, q):
        self.clear()
        sys.stdout.write("\033[?25h")
        self.asking, asked = True, time.time()
        try:
            a = self.question(q)
        except KeyboardInterrupt:
            print()
            a = None
        finally:
            self.asking = False
            self.start += time.time() - asked       # only count the time it works
        sys.stdout.write("\033[?25l")
        try:
            if a is None:                   # Ctrl+C / Ctrl+D: closing its input makes the command stop
                self.stopped = True
                p.stdin.close()
            else:
                self.echo = a or None
                p.stdin.write((a + "\n").encode())
                p.stdin.flush()
        except (OSError, ValueError):
            pass


class Pacman(View):
    OPS = {"installing": "installed", "upgrading": "updated", "reinstalling": "reinstalled",
           "downgrading": "downgraded", "removing": "removed"}
    # pacman's own running commentary: the status line covers it
    CHATTER = re.compile(
        r"(resolving dependencies|looking for (conflicting|inter-conflicts)|checking (dependencies|keyring|package integrity|"
        r"for file conflicts|available disk space)|loading package files|downloading required keys)"
        r"|:: (Synchronizing package databases|Starting full system upgrade|Processing package changes)"
        r"| \S+ is up to date$|Optional dependencies for |New optional dependencies for |    \S+(: .*| \[installed\]|$)")

    def __init__(self, args):
        # line by line: into a pipe pacman holds output back, even the choices of a question it's asking
        super().__init__(["sudo", "stdbuf", "-oL", "pacman", *args], "pacman")
        self.args = args
        # yay asked already: about the whole update, or with the review of an AUR package (see init.lua)
        self.confirmed = os.environ.get("PAC_CONFIRMED") or ("-U" in args and os.environ.get("PAC_CONFIRMED_AUR"))
        self.phase = "plan"
        self.items, self.sizes, self.context, self.notes = [], {}, [], []
        self.missing, self.counts = [], {}
        self.current, self.said, self.pacnew, self.failed = "", False, 0, False
        self.errors, self.again = set(), set()
        self.quiet = args[:1] in (["-D"], ["-Sy"], ["-S", "-y"]) or "-D" in args
        try:
            out = subprocess.run(["pacman", "-Q"], capture_output=True, text=True).stdout
            self.old = dict(x.split(" ", 1) for x in out.splitlines() if " " in x)
        except OSError:
            self.old = {}

    def line(self, t, err):
        if err:
            return self.error(t)
        if m := re.match(r"(\w+) (\S+)\.\.\.$", t):
            if m[1] in self.OPS:
                if self.phase != "change":
                    self.phase, self.done = "change", 0
                    self.total = len(self.items) if len(self.items) > 1 else 0
                self.counts.setdefault(self.OPS[m[1]], []).append(m[2])
                self.current, self.done = m[2], self.done + 1
                self.status = f"{m[1].capitalize()}  {m[2]}"
                return
        if m := re.match(r"Packages \((\d+)\) (.*)", t):
            self.items = [self.item(x) for x in re.split(r"  +", m[2].strip())]
        elif m := re.match(r"(Total Download Size|Total Installed Size|Total Removed Size|Net Upgrade Size): +(.*)", t):
            if not m[2].startswith("0.00 "):
                self.sizes[m[1].split()[1]] = m[2].replace("MiB", "MB").replace("GiB", "GB").replace("KiB", "KB")
        elif t.startswith(":: Retrieving packages"):
            self.phase = "download"
            self.missing = [i for i in self.items if i[2] and not self.cached(i)]
            self.done, self.total = 0, len(self.missing) if len(self.missing) > 1 else 0
            self.status = "Downloading"
        elif re.match(r" \S+ downloading\.\.\.$", t):
            if self.phase == "plan":            # the package databases
                self.status = "Checking for updates"
        elif t.startswith((":: Running pre-transaction hooks", ":: Running post-transaction hooks")):
            self.phase, self.total = "hooks", 0
            self.status = "Getting ready" if "pre-" in t else "Finishing up"
        elif self.phase == "hooks" and (m := re.match(r"\( *\d+/\d+\) (.*?)\.*$", t)):
            self.status = f"Finishing up · {m[1]}"
        elif m := re.match(r":: (Restart needed|New config files?): (.*)", t):       # the after-update hook
            self.notes.append((yellow("!"), f"{m[1]}: {m[2]}"))
        elif t.strip() == "there is nothing to do":
            self.say(f"{green('✓')} {'Everything is up to date' if 'u' in self.short() else 'Nothing to do'}")
            self.said = True
        elif self.CHATTER.match(t) or not t.strip():
            if self.phase == "plan" and not self.status:
                self.status = "Checking for updates" if self.quiet or "y" in self.short() else "Checking"
        elif self.phase == "plan":
            self.context.append(t)
        elif self.phase == "change":
            self.notes.append((dim(self.current), t.strip()))
        elif re.match(r"(==> )?(warning|error)\b", t, re.I) and "Possibly missing firmware" not in t:
            self.notes.append((yellow("!"), re.sub(r"^==> ", "", t)))

    def error(self, t):
        if not t.strip() or t.startswith(("Errors occurred, no packages", "Interrupt signal received")):
            return
        if t.startswith("error:"):
            self.failed = True
            if t in self.errors:
                return
            self.errors.add(t)
            self.say(f"{red('✗')} {t[6:].strip()}")
        elif re.match(r"warning: .* installed as .*\.pacnew$", t):
            self.pacnew += 1
        elif t.startswith("warning:"):
            t = t[8:].strip()
            if m := re.match(r"(\S+) is up to date -- reinstalling$", t):
                self.again.add(m[1])        # the plan says it
                return
            if re.search(r"(is up to date -- skipping|is newer than|ignoring package (upgrade|replacement))", t):
                self.say(dim(t))
            else:
                self.say(f"{yellow('!')} {t}")
        else:
            self.say(t)             # e.g. which package owns a conflicting file, or sudo itself

    def item(self, text):
        removal = text.endswith("[removal]") or self.is_removal()
        name, ver, rel = text.removesuffix("[removal]").strip().rsplit("-", 2)
        if removal:
            return (name, f"{ver}-{rel}", "", "removed")
        old, new = self.old.get(name, ""), f"{ver}-{rel}"
        return (name, old, new, after(name) if old else "")

    def label(self, item):
        """The version it already has: pacman said it reinstalls it, or else this one goes (a conflict)."""
        name, old, new, _ = item
        if not old or old != new:
            return item
        return (name, "", new, "reinstall") if f"{name}-{new}" in self.again else (name, old, "", "removed")

    def short(self):
        return "".join(a[1:] for a in self.args if re.match(r"-[A-Za-z]+$", a))

    def is_removal(self):
        return "R" in self.short()

    @staticmethod
    def cached(item):
        """The item's file in pacman's cache; pacman moves it there once it's complete."""
        files = glob.glob(f"/var/cache/pacman/pkg/{glob.escape(f'{item[0]}-{item[2]}')}-*.pkg.tar.*[!g]")
        return files[0] if files else None

    def draw(self):
        if self.phase == "download":
            have = [f for f in map(self.cached, self.missing) if f]
            self.done = len(have)
            size = sum(os.path.getsize(f) for f in have if os.path.exists(f))
            self.status = f"Downloading  {human(size)} of {self.sizes.get('Download', '')}" if self.total else \
                f"Downloading {self.missing[0][0] if self.missing else ''}"
        super().draw()

    def question(self, q):
        if re.search(r"Proceed with (installation|download)|Do you want to remove these packages", q):
            self.items = [self.label(i) for i in self.items]
            removed = [i for i in self.items if i[3] == "removed"]
            if self.confirmed and not (removed and not self.is_removal()):
                return "y"
            return "y" if self.ask_proceed(removed) else "n"
        for c in self.context[-30:]:        # what it is asking about (a list of providers, say)
            print(f"  {c}")
        self.context = []
        q = re.sub(r"^:: ", "", q)
        sys.stdout.write(f"  {yellow('?')} {q} ")
        sys.stdout.flush()
        return tty_line()

    def ask_proceed(self, removed):
        n, sizes = len(self.items), self.sizes
        if self.is_removal():
            title, word = "Remove", "Remove"
            facts = [plural(n, "package"), f"frees {sizes['Removed']}" if "Removed" in sizes else ""]
        else:
            title, word = ("Updates", "Update") if "u" in self.short() else ("Install", "Install")
            facts = [plural(n - len(removed), "package"), f"{len(removed)} removed" if removed else "", f"{sizes['Download']} to download" if "Download" in sizes else "",
                     f"{sizes['Installed']} installed" if "Installed" in sizes and word == "Install" else ""]
        items = sorted(self.items, key=lambda i: (i[3] != "removed", not i[3], i[0]))
        return ask_plan(f"{word} now?", title, facts, items) is True

    def finish(self, code):
        if code == 0 and self.counts:
            what = [f"{v} {', '.join(p) if len(p) <= 3 else len(p)}" for v, p in self.counts.items()]
            self.say(f"{green('✓')} " + " · ".join(what).capitalize() + dim(f"   {took(time.time() - self.start)}"))
        elif code == 0 and self.phase == "download":
            self.say(f"{green('✓')} Downloaded {plural(len(self.missing), 'package')}")
        seen = set()
        for who, text in self.notes[:16]:
            if (who, text) not in seen:
                seen.add((who, text))
                print(f"    {who}  {text}")
        if len(self.notes) > 16:
            print(dim(f"    … {len(self.notes) - 16} more lines in {tilde(self.log_path)}"))
        if self.pacnew and not os.path.exists(HOOK):
            print(f"    {yellow('!')}  {plural(self.pacnew, 'new config file')} to merge: pacdiff -s")
        if code and not self.said:
            if self.failed:
                for c in self.context[:8]:          # the reasons: what needs it, which files clash
                    print(f"    {re.sub('^:: ', '', c)}")
                if len(self.context) > 8:
                    print(dim(f"    … and {len(self.context) - 8} more"))
                print(dim(f"    full output: {tilde(self.log_path)}"))
            else:
                print(dim("  Nothing changed." if self.phase == "plan" else f"  Stopped. Full output: {tilde(self.log_path)}"))


class Makepkg(View):
    STEPS = (("Retrieving sources", "Downloading sources"), ("Validating", "Checking sources"), ("Extracting", "Unpacking"),
             ("Starting prepare", "Preparing"), ("Starting pkgver", "Preparing"), ("Starting build", "Building"),
             ("Starting check", "Testing"), ("Starting package", "Packaging"), ("Tidying", "Packaging"),
             ("Creating package", "Packaging"), ("Finished making", "Built"))

    def __init__(self, args):
        name = os.path.basename(os.getcwd())
        super().__init__(["makepkg", *args], f"build-{name}")
        self.name, self.step, self.tail, self.built = name, "Preparing", [], False
        self.status = f"{self.step} {name}"

    def line(self, t, err):
        if not t.strip():
            return
        self.tail = (self.tail + [t])[-25:]
        if m := re.match(r"==> (?:ERROR|WARNING): (.*)", t):
            if "ERROR" in t[:10]:
                self.say(f"{red('✗')} {self.name}: {m[1]}")
        for start, step in self.STEPS:
            if t.startswith(f"==> {start}"):
                self.step = step
                self.built |= step == "Built"
        self.status = f"{self.step} {self.name}"

    def question(self, q):
        for t in self.tail[-6:]:
            print(dim(f"  {t}"))
        sys.stdout.write(f"  {yellow('?')} {q} ")
        sys.stdout.flush()
        return tty_line()

    def finish(self, code):
        if code == 0 and self.built and "--nobuild" not in self.argv:
            self.say(f"{green('✓')} Built {self.name}" + dim(f"   {took(time.time() - self.start)}"))
        elif code and not self.stopped:
            print()
            for t in self.tail:
                print(dim(f"    {t}"))
            print(f"\n  {red('✗')} {self.name} didn't build   " + dim(f"full output: {tilde(self.log_path)}"))


def tilde(p):
    return p.replace(os.path.expanduser("~"), "~", 1)


def changes_packages(args):
    """Whether these pacman arguments install, update or remove (rather than search, list or clean)."""
    short = "".join(a[1:] for a in args if re.match(r"-[A-Za-z]+$", a))
    longs = {a.split("=")[0] for a in args if a.startswith("--")}
    if longs & {"--help", "--print", "--search", "--info", "--list", "--groups", "--clean", "--version", "--verbose"}:
        return False
    if "S" in short or "--sync" in longs:
        return not re.search(r"[silgcphVv]", short)
    if "U" in short or "--upgrade" in longs:
        return not re.search(r"[phv]", short)
    return ("R" in short or "--remove" in longs) and not re.search(r"[phv]", short)


def main():
    args = sys.argv[1:]
    if args[:1] == ["plan"] and len(args) == 2:
        return plan_file(args[1])
    if args[:1] == ["review"] and len(args) == 3:
        return review(args[1], args[2])
    if not args or args[0] not in ("sudo", "makepkg"):
        print(__doc__.strip())
        return 0 if not args or args[0] in ("-h", "--help") else 2
    tool, rest = args[0], args[1:]
    clean = sys.stdout.isatty() and sys.stderr.isatty() and not os.environ.get("PAC_PLAIN")
    if tool == "sudo" and clean and rest[:1] == ["pacman"] and changes_packages(rest[1:]):
        # the password first, on the normal screen: nothing may draw over it
        if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode and subprocess.run(["sudo", "-v"]).returncode:
            return 1
        view = Pacman(rest[1:])
    elif tool == "makepkg" and clean and not {"--packagelist", "--printsrcinfo", "-h", "--help", "-V", "--version"} & set(rest):
        view = Makepkg(rest)
    else:
        os.execvp(tool, args)
    code = view.run()
    view.finish(code)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
