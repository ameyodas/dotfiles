#!/usr/bin/env python3
"""Ask Claude about anything on screen (Super+A).

Select text anywhere, press Super+A: a card shows it with Explain / Fix / Translate / Shorten /
Reply, or type your own question (Enter). The answer streams in; then
  Copy      (Ctrl+C with nothing selected, or the button)  answer to the clipboard
  Replace   (Ctrl+R)  pastes the answer over your selection in the window you came from
                      (only for a selection: with --clipboard / --file there's nothing to replace)
and you can keep asking follow-ups. Esc clears what you're typing, then closes; so do Super+A again
and a click outside (it's a card like Spotlight). With nothing selected it's a plain question box.

  desk ask-claude --daemon           resident (ask-claude.service); Super+A sends it SIGUSR1
  desk ask-claude                    the selected text (primary selection)
  desk ask-claude --clipboard        the clipboard instead
  desk ask-claude --file PATH        the text in a file (the clipboard manager and clipboard actions)
  desk ask-claude ... --do fix       start an action right away (explain/fix/translate/shorten/reply)
  desk ask-claude --ask "question"   ask it right away (Spotlight's "?" when the service isn't running;
                                   the service takes it as SIGUSR2 + $XDG_RUNTIME_DIR/ask-claude.question)

Uses the `claude` command (your Claude Code sign-in), the fast model, no tools, no saved
session. Nothing leaves the machine until you pick an action or ask.
"""
import os
import sys
DESK = os.environ.get("DESK") or os.path.expanduser("~/.local/bin/desk")   # runs the other desk scripts by name

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
import layer_shell  # noqa: E402   gtk4-layer-shell: preloaded before GTK (layer_shell.py)
layer_shell.preload()

import atexit  # noqa: E402
import html  # noqa: E402
import signal  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

import gi  # noqa: E402
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GLibUnix", "2.0")
from gi.repository import Gdk, Gio, GLib, GLibUnix, Gtk  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from theme_css import LayerCard, Theme  # noqa: E402   the shared card and look
layer_shell.forget()   # programs started from here get the LD_PRELOAD we started with
PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ask-claude.pid")
QUESTION = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ask-claude.question")   # from Spotlight   # Super+A again closes this one

APP_ID = "dev.ameyo.AskClaude"
MODEL = "haiku"
SKIP = os.path.expanduser("~/.cache/clip-actions/skip")   # clip-actions.py ignores this text once

SYSTEM = ("You help with text the user selected on their Linux desktop. Answer directly, with no "
          "preamble and no sign-off. Keep it short unless asked for more. Light markdown "
          "(bold, `code`, lists, code blocks) is fine.")
# (label, instruction, result replaces the selection?)
ACTIONS = {
    "explain": ("Explain", "Explain this briefly and clearly.", False),
    "fix": ("Fix", "Fix the mistakes in this (spelling, grammar, or bugs if it's code). "
            "Reply with only the corrected text, nothing else.", True),
    "translate": ("Translate", "Translate this into English (if it's already English, into Hindi). "
                  "Reply with only the translation.", True),
    "shorten": ("Shorten", "Make this shorter and clearer, same meaning and tone. "
                "Reply with only the new text.", True),
    "reply": ("Reply", "Draft a short, friendly reply to this message. Reply with only the reply text.", True),
}

CSS = """
window.ask {
  /* the card frame (theme_css.LayerCard, shared .card) draws the glass, outline and corners */
  color: @foreground;
  font-family: "SF Pro Text";
  font-size: 13px;
}
.head { font-size: 12px; color: @text2; }
.source {
  background: @fill;
  border-radius: var(--r-card);
  padding: 10px 12px;
  font-family: "Hack Nerd Font";
  font-size: 12px;
  color: @fg;
}
.chips button {
  background: @fill;
  border: none;
  border-radius: 999px;
  padding: 4px 14px;
  min-height: 0;
  color: @fg;
  box-shadow: none;
}
.chips button:hover { background: @hover; }
.chips button.on { background: @selected; }
entry.ask {
  background: @fill;
  border: 1px solid @line;
  border-radius: var(--r-card);
  padding: 6px 10px;
  min-height: 24px;
  color: @fg;
  box-shadow: none;
  outline: none;
}
.answer { font-size: 13.5px; line-height: 1.35; }
.answer selection { background: @selected; }
scrolledwindow, viewport { background: transparent; }
.status { font-size: 11px; color: @text3; }
.footer button {
  background: @selected;
  border: none;
  border-radius: var(--r-chip);
  padding: 4px 12px;
  min-height: 0;
  color: @fg;
  box-shadow: none;
}
.footer button:hover { background: @hover; }
"""


def read_selection(clipboard):
    cmd = ["wl-paste", "--no-newline"] + ([] if clipboard else ["--primary"])
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=1).stdout
    except Exception:
        return ""
    return out.strip("\n")[:12000]


def active_window():
    try:
        return json.loads(subprocess.run(["hyprctl", "activewindow", "-j"], capture_output=True,
                                         text=True, timeout=1).stdout or "{}")
    except Exception:
        return {}


def to_markup(md):
    """Just enough markdown for a chat answer, as Pango markup."""
    out, code = [], None
    for line in md.split("\n"):
        if line.strip().startswith("```"):
            if code is None:
                code = []
            else:
                body = html.escape("\n".join(code))
                out.append(f'<span font_family="Hack Nerd Font" size="92%" background="#ffffff12">{body}</span>')
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        s = html.escape(line)
        s = re.sub(r"`([^`]+)`", r'<span font_family="Hack Nerd Font" background="#ffffff14">\1</span>', s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            s = f"<b>{m.group(2)}</b>"
        s = re.sub(r"^(\s*)[-*]\s", r"\1•  ", s)
        out.append(s)
    if code is not None:                                   # still streaming a code block
        out.append(f'<span font_family="Hack Nerd Font" size="92%" background="#ffffff12">'
                   f'{html.escape(chr(10).join(code))}</span>')
    return "\n".join(out)


def chip(label, cb):
    b = Gtk.Button(label=label)
    b.set_cursor(Gdk.Cursor.new_from_name("pointer"))
    b.connect("clicked", lambda *_: cb())
    return b


class Ask(Gtk.Application):
    def __init__(self, text, origin, start_action, source="selection", daemon=False):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.daemon, self.win, self.proc = daemon, None, None
        self.reset(text, origin, start_action, source)

    def reset(self, text, origin, start_action, source):
        """A new question: what it's about, and nothing asked yet."""
        self.text, self.origin, self.start_action = text, origin, start_action
        self.source = source
        self.can_replace = bool(text) and source == "selection"
        self.history = []          # [(question, answer)]
        self.answer = ""
        self.replaceable = False
        self.started = 0.0
        self.start_question = None  # asked as soon as the card is up (Spotlight's "?")

    def do_activate(self):
        self.theme = Theme(CSS)                       # the shared design values + this card's own CSS
        if self.daemon:
            # resident (ask-claude.service): GTK is loaded once, so Super+A (SIGUSR1) shows the card
            # at once instead of after ~0.4 s of start-up; a fresh card is built for every question
            self.hold()
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.toggle)
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, self.handed_question)
            return
        self.open_card()

    def toggle(self):
        """Super+A: read the selection and the window you're in now, and show the card; or close it."""
        if self.win is not None and self.win.get_visible():
            self.close()
        else:
            self.reset(read_selection(False), active_window(), None, "selection")
            self.open_card()
        return True

    def handed_question(self):
        """Spotlight's "?": a question handed over in a file, asked in a fresh card."""
        try:
            with open(QUESTION) as f:
                q = f.read().strip()
            os.remove(QUESTION)
        except OSError:
            return True
        if self.win is not None and self.win.get_visible():
            self.close()
        self.reset("", {}, None, "question")
        self.start_question = q or None
        self.open_card()
        return True

    def open_card(self):
        self.theme.load()                             # a new wallpaper's colours
        win = Gtk.ApplicationWindow(application=self, title="Ask Claude")
        win.add_css_class("ask")
        self.win = win

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=16, margin_bottom=14, margin_start=18, margin_end=18)
        win.set_child(box)
        # a card like Spotlight: rises in at the keyboard spot, a click outside closes it
        self.card = LayerCard(win, "ask", self, (680, 520), on_outside=self.close)
        self.card.wrap()
        if not self.daemon:
            # a one-off card (clip-actions, the clipboard manager): a plain Super+A meanwhile sends
            # it SIGTERM (see main)
            with open(PIDFILE, "w") as f:
                f.write(str(os.getpid()))
            atexit.register(lambda: os.path.exists(PIDFILE) and open(PIDFILE).read().strip() == str(os.getpid())
                            and os.remove(PIDFILE))
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (self.close(), False)[1])

        head = Gtk.Label(xalign=0, use_markup=True, label='<span font_family="tabler-icons" size="120%" rise="-1198"></span>  Ask Claude' + GLib.markup_escape_text(
            f"  ·  from {self.origin.get('class', '')}" if self.can_replace and self.origin.get("class")
            else "  ·  from the clipboard" if self.text else ""))
        head.add_css_class("head")
        box.append(head)

        if self.text:
            lines = self.text.split("\n")
            preview = "\n".join(lines[:4]) + ("\n…" if len(lines) > 4 else "")
            src = Gtk.Label(label=preview, xalign=0, wrap=True, wrap_mode=2, max_width_chars=80,
                            ellipsize=0, lines=5, selectable=False)
            src.add_css_class("source")
            box.append(src)
            chips = Gtk.Box(spacing=8)
            chips.add_css_class("chips")
            self.chip_buttons = {}
            for i, (key, (label, _, _)) in enumerate(ACTIONS.items(), 1):
                b = chip(label, lambda k=key: self.ask_action(k))
                b.set_tooltip_text(f"Ctrl+{i}")
                self.chip_buttons[key] = b
                chips.append(b)
            box.append(chips)

        self.entry = Gtk.Entry(placeholder_text="Ask anything about it…" if self.text else "Ask Claude anything…")
        self.entry.add_css_class("ask")
        self.entry.connect("activate", lambda e: self.ask_custom(e.get_text()))
        box.append(self.entry)

        self.label = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=2, selectable=True,
                               use_markup=True, vexpand=True)
        self.label.add_css_class("answer")
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.label)
        self.scroll = scroll
        box.append(scroll)

        foot = Gtk.Box(spacing=8)
        foot.add_css_class("footer")
        self.status = Gtk.Label(xalign=0, hexpand=True, label="Esc closes")
        self.status.add_css_class("status")
        foot.append(self.status)
        self.copy_btn = chip("Copy", self.copy)
        self.replace_btn = chip("Replace selection", self.replace)
        self.replace_btn.set_tooltip_text("Ctrl+R: paste the answer over your selection")
        foot.append(self.copy_btn)
        foot.append(self.replace_btn)
        box.append(foot)
        self.set_done(False)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        win.add_controller(keys)

        self.card.show()
        self.entry.grab_focus()
        if self.start_action in ACTIONS and self.text:
            self.ask_action(self.start_action)
        elif self.start_question:
            self.ask_custom(self.start_question)
            self.start_question = None

    # ── keys
    def on_key(self, ctl, keyval, code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        name = Gdk.keyval_name(keyval) or ""
        if name == "Escape":                          # clear what you're typing first, then close
            if self.entry.get_text():
                self.entry.set_text("")
            else:
                self.close()
            return True
        if ctrl and name in "12345" and len(name) == 1 and self.text:
            self.ask_action(list(ACTIONS)[int(name) - 1])
            return True
        if ctrl and name.lower() == "r" and self.answer and not self.proc and self.can_replace:
            self.replace()
            return True
        if ctrl and name.lower() == "c" and self.answer and not self.label.get_selection_bounds()[0] \
                and not self.entry.get_selection_bounds():
            self.copy()
            return True
        return False

    # ── asking
    def ask_action(self, key):
        label, instruction, replaceable = ACTIONS[key]
        for k, b in getattr(self, "chip_buttons", {}).items():
            (b.add_css_class if k == key else b.remove_css_class)("on")
        self.history = []                                  # an action starts a fresh thread
        self.query(instruction, replaceable, shown=label)

    def ask_custom(self, q):
        q = q.strip()
        if not q or self.proc:
            return
        self.entry.set_text("")
        self.query(q, False, shown=q)

    def build_prompt(self, question):
        parts = []
        if self.text:
            parts.append(f"<selected_text>\n{self.text}\n</selected_text>")
        for q, a in self.history:
            parts.append(f"Earlier you were asked: {q}\nYou answered:\n{a}")
        parts.append(question)
        return "\n\n".join(parts)

    def query(self, question, replaceable, shown):
        if self.proc:
            self.proc.force_exit()
        prompt = self.build_prompt(question)
        self.pending_q, self.replaceable = question, replaceable
        self.answer = ""
        self.label.set_markup("")
        self.set_done(False)
        self.status.set_text("Thinking…")
        self.started = time.monotonic()
        argv = ["claude", "-p", "--model", MODEL, "--tools", "", "--no-session-persistence",
                "--setting-sources", "", "--strict-mcp-config", "--system-prompt", SYSTEM,
                "--output-format", "stream-json", "--include-partial-messages", "--verbose"]
        try:
            self.proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE
                                           | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self.fail(f"Couldn't run claude: {e.message}")
            return
        stdin = self.proc.get_stdin_pipe()
        stdin.write_all(prompt.encode(), None)
        stdin.close(None)
        self.out = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        self.out.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_line, self.proc)

    def on_line(self, stream, res, proc):
        if proc is not self.proc:
            return
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            line = None
        if line is None:
            self.finish(proc)
            return
        try:
            ev = json.loads(line)
        except ValueError:
            ev = {}
        if ev.get("type") == "stream_event":
            d = ev.get("event", {}).get("delta", {})
            if d.get("type") == "text_delta":
                self.answer += d.get("text", "")
                self.label.set_markup(to_markup(self.answer))
                adj = self.scroll.get_vadjustment()
                GLib.idle_add(lambda: adj.set_value(adj.get_upper()) and False)
        elif ev.get("type") == "result" and ev.get("is_error"):
            self.error = ev.get("result") or "Claude returned an error"
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_line, proc)

    def finish(self, proc):
        self.proc = None
        if not self.answer.strip():
            err = ""
            try:
                err = proc.get_stderr_pipe().read_bytes(4096, None).get_data().decode(errors="replace")
            except Exception:
                pass
            msg = getattr(self, "error", "") or err.strip().splitlines()[-1:] or ["No answer"]
            self.fail(msg if isinstance(msg, str) else msg[0])
            return
        self.history.append((self.pending_q, self.answer.strip()))
        self.status.set_text(f"{time.monotonic() - self.started:.1f}s · Ctrl+C copy"
                             + (" · Ctrl+R replace" if self.can_replace else "") + " · ask a follow-up below")
        self.entry.set_placeholder_text("Ask a follow-up…")
        self.set_done(True)

    def fail(self, msg):
        self.proc = None
        if "login" in msg.lower() or "logged in" in msg.lower():
            msg += "  (run `claude` in a terminal and /login)"
        self.label.set_markup(f'<span foreground="#f0a0a0">{html.escape(msg)}</span>')
        self.status.set_text("Esc closes")

    def set_done(self, done):
        self.copy_btn.set_visible(done)
        self.replace_btn.set_visible(done and self.can_replace)

    # ── results
    def result_text(self):
        a = self.answer.strip()
        m = re.fullmatch(r"```[\w-]*\n(.*?)\n```", a, re.S)      # a lone code block: its contents
        return m.group(1) if m else a

    def put_clipboard(self, text):
        import hashlib
        os.makedirs(os.path.dirname(SKIP), exist_ok=True)
        with open(SKIP, "w") as f:
            f.write(hashlib.sha1(text.encode()).hexdigest())
        subprocess.run(["wl-copy"], input=text.encode())

    def copy(self):
        self.put_clipboard(self.result_text())
        self.status.set_text("Copied")

    def replace(self):
        """Answer to the clipboard, back to the window it came from, paste over the selection."""
        text = self.result_text()
        self.put_clipboard(text)
        addr = self.origin.get("address", "")
        self.card.hide()
        script = "sleep 0.25; "
        if addr:
            script += f"hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{addr}\" }})' >/dev/null 2>&1; sleep 0.1; "
        # desk/actions/paste.sh: Ctrl+Shift+V in terminals, Ctrl+V elsewhere, pressed by Hyprland
        script += f'"$HOME/.local/bin/desk" paste key "{addr}"'
        subprocess.Popen(["sh", "-c", script], start_new_session=True)
        GLib.timeout_add(100, lambda: (self.close(), False)[1])

    def close(self):
        if self.proc:
            self.proc.force_exit()
            self.proc = None
        if not self.daemon:
            self.quit()
        elif self.win is not None:                    # resident: drop this card, the next is built fresh
            self.card.hide()
            self.win.destroy()
            self.card.catch.destroy()
            self.win = None


def running():
    """The pid of an Ask Claude card that's open (its pid file, if that process is alive)."""
    try:
        pid = int(open(PIDFILE).read().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as f:     # still Ask Claude (pids get reused)
            if b"ask-claude.py" not in f.read():
                return None
        return pid
    except (OSError, ValueError):
        return None


def main():
    args = sys.argv[1:]
    if "--daemon" in args:                    # ask-claude.service: Super+A signals it (SIGUSR1)
        Ask("", {}, None, daemon=True).run([])
        return
    # Super+A again (no arguments): close the open window instead of opening a second one.
    # With --do / --file (clip-actions hands over a specific text) a new window always opens.
    if not args and (pid := running()):
        os.kill(pid, signal.SIGTERM)          # it closes itself (and stops a running answer)
        return
    if "--ask" in args:                       # a question from Spotlight ("?"), asked right away
        ask = Ask("", {}, None, "question")
        ask.start_question = " ".join(args[args.index("--ask") + 1:]).strip() or None
        ask.run([])
        return
    action = args[args.index("--do") + 1] if "--do" in args and args.index("--do") + 1 < len(args) else None
    origin = active_window()
    if "--file" in args and args.index("--file") + 1 < len(args):
        path = args[args.index("--file") + 1]
        try:
            text, source = open(path, errors="replace").read()[:12000].strip("\n"), "file"
        finally:
            try:
                os.remove(path)                               # a one-off hand-over file
            except OSError:
                pass
    else:
        text, source = read_selection("--clipboard" in args), "clipboard" if "--clipboard" in args else "selection"
    Ask(text, origin, action, source).run([])


if __name__ == "__main__":
    main()
