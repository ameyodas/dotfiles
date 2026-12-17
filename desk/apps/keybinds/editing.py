"""Recording a shortcut, the editor form, and saving (with Undo). Mixed into Window: these are its
methods, kept in their own file because the window is long."""
import copy
import json

from gi.repository import Gdk, GLib, Gtk

import hypr_binds as binds   # the binds, shared with the command palette
from data import DISPATCHERS, MOD_LABEL, MOD_ORDER, MOD_SYMS, hypr, mods_text
from widgets import button, label


class EditMixin:
    # --- recording a shortcut ------------------------------------------------------------------------
    def on_grab_mods(self, c, state):
        if self.recording:
            self.on_modifiers(c, state)
            held = self.layer() if self.held else set()
            self.rec_btn.set_label((mods_text(held) + " + …") if held else "Press the shortcut…")
        return False

    def on_grab_key(self, _c, keyval, keycode, state):
        if not self.recording:
            return False
        name = self.layout.base.get(keycode)
        if name in MOD_SYMS or name in ("Caps_Lock", "ISO_Level3_Shift", None):
            return True
        mods = set()
        for m, mask in (("SUPER", Gdk.ModifierType.SUPER_MASK), ("CTRL", Gdk.ModifierType.CONTROL_MASK),
                        ("ALT", Gdk.ModifierType.ALT_MASK), ("SHIFT", Gdk.ModifierType.SHIFT_MASK)):
            if state & mask:
                mods.add(m)
        self.stop_recording()
        self.set_combo(binds.join(mods, name.upper() if len(name) == 1 else name))
        return True

    def start_recording(self):
        if self.recording:
            self.stop_recording()
            return
        self.recording = True
        hypr("dispatch", 'hl.dsp.submap("keycapture")')
        self.rec_btn.add_css_class("on")
        self.rec_btn.set_label("Press the shortcut…")
        self.set_focus(None)
        self.rec_started = GLib.get_monotonic_time()
        GLib.timeout_add(250, self.watch_submap)

    def watch_submap(self):
        """Esc (Hyprland's, in the submap) or 15 s without a key ends recording."""
        if not self.recording:
            return False
        if hypr("submap") != "keycapture" or GLib.get_monotonic_time() - self.rec_started > 15_000_000:
            self.stop_recording()
            self.update_combo_label()
            return False
        return True

    def stop_recording(self):
        if not self.recording:
            return
        self.recording = False
        hypr("dispatch", 'hl.dsp.submap("reset")')
        self.rec_btn.remove_css_class("on")
        self.held = set()

    # --- editor --------------------------------------------------------------------------------------
    def edit(self, it, combo=None):
        self.editing = it
        e = copy.deepcopy(it.entry) if it != "new" else {
            "keys": combo or "", "desc": "", "group": self.guess_group(), "exec": ""}
        self.clear(self.editor)
        new = it == "new"

        top = Gtk.Box(spacing=8)
        top.append(label("New shortcut" if new else "Edit shortcut", "ptitle", hexpand=True))
        self.err = label("", "err")
        top.append(self.err)
        if not new:
            top.append(button("Delete", ("pill", "danger"), lambda: self.delete(it)))
        top.append(button("Cancel", ("pill",), self.cancel_edit))
        self.save_btn = button("Save", ("pill", "primary"), self.save_edit)
        top.append(self.save_btn)
        self.editor.append(top)

        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        self.editor.append(grid)
        r = 0

        # keys: record or set by hand
        grid.attach(label("Shortcut", "flbl"), 0, r, 1, 1)
        kb = Gtk.Box(spacing=6)
        self.rec_btn = button("", ("pill", "rec"), self.start_recording, "Record: press the combination (Esc cancels)")
        kb.append(self.rec_btn)
        self.mod_checks = {}
        for m in MOD_ORDER:
            c = Gtk.ToggleButton(label=MOD_LABEL[m])
            c.add_css_class("chip")
            c.connect("toggled", lambda *_: self.combo_changed())
            self.mod_checks[m] = c
            kb.append(c)
        self.key_entry = Gtk.Entry(placeholder_text="key: E, slash, Print, mouse:272…", hexpand=True)
        self.key_entry.connect("changed", lambda *_: self.combo_changed())
        kb.append(self.key_entry)
        grid.attach(kb, 1, r, 1, 1)
        r += 1
        self.conflict = label("", "warn", wrap=True)
        grid.attach(self.conflict, 1, r, 1, 1)
        r += 1

        grid.attach(label("Description", "flbl"), 0, r, 1, 1)
        self.desc_entry = Gtk.Entry(text=e.get("desc", ""), hexpand=True, placeholder_text="What it does")
        grid.attach(self.desc_entry, 1, r, 1, 1)
        r += 1

        grid.attach(label("Group", "flbl"), 0, r, 1, 1)
        gb = Gtk.Box(spacing=6)
        self.group_entry = Gtk.Entry(text=e.get("group", ""), width_chars=14)
        gb.append(self.group_entry)
        for g in self.groups():
            gb.append(button(g, ("chip",), lambda g=g: self.group_entry.set_text(g)))
        grid.attach(gb, 1, r, 1, 1)
        r += 1

        grid.attach(label("Does", "flbl"), 0, r, 1, 1)
        ab = Gtk.Box(spacing=6)
        self.kind_cmd = Gtk.ToggleButton(label="Run a command")
        self.kind_dsp = Gtk.ToggleButton(label="Hyprland action")
        self.kind_dsp.set_group(self.kind_cmd)
        for b in (self.kind_cmd, self.kind_dsp):
            b.add_css_class("chip")
            b.connect("toggled", lambda *_: self.kind_changed())
            ab.append(b)
        grid.attach(ab, 1, r, 1, 1)
        r += 1

        self.cmd_entry = Gtk.Entry(text=e.get("exec", ""), hexpand=True,
                                   placeholder_text="command, e.g. kitty  or  ~/.local/bin/desk ocr")
        self.dsp_box = Gtk.Box(spacing=6)
        dsps = list(DISPATCHERS)
        if e.get("dsp") and e["dsp"] not in dsps:
            dsps.append(e["dsp"])
        self.dsp_names = dsps
        self.dsp_drop = Gtk.DropDown.new_from_strings(dsps)
        self.dsp_drop.set_enable_search(True)
        if e.get("dsp"):
            self.dsp_drop.set_selected(dsps.index(e["dsp"]))
        self.dsp_box.append(self.dsp_drop)
        self.arg_entry = Gtk.Entry(hexpand=True, placeholder_text='argument as JSON, e.g. {"workspace": 3}  (optional)',
                                   text=json.dumps(e["arg"], ensure_ascii=False) if "arg" in e else "")
        self.dsp_box.append(self.arg_entry)
        stackd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        stackd.append(self.cmd_entry)
        stackd.append(self.dsp_box)
        grid.attach(stackd, 1, r, 1, 1)
        r += 1

        grid.attach(label("Options", "flbl"), 0, r, 1, 1)
        ob = Gtk.Box(spacing=14)
        opts = e.get("opts", {})
        self.opt = {}
        for k, t in (("repeating", "Repeat while held"), ("locked", "Works on the lock screen"),
                     ("release", "Fire on release")):
            c = Gtk.CheckButton(label=t, active=bool(opts.get(k)))
            self.opt[k] = c
            ob.append(c)
        grid.attach(ob, 1, r, 1, 1)
        self.extra_opts = {k: v for k, v in opts.items() if k not in self.opt and k != "mouse"}

        (self.kind_dsp if e.get("dsp") else self.kind_cmd).set_active(True)
        self.kind_changed()
        self.set_combo(e.get("keys", ""))
        self.stack.set_visible_child_name("edit")
        GLib.idle_add(lambda: self.desc_entry.grab_focus() and False)

    def groups(self):
        out = []
        for i in self.items:
            if i.group and i.group not in out:
                out.append(i.group)
        return out

    def guess_group(self):
        if self.selected is not None:
            for i in self.on_place(self.selected):
                if i.group:
                    return i.group
        return ""

    def kind_changed(self):
        dsp = self.kind_dsp.get_active()
        self.cmd_entry.set_visible(not dsp)
        self.dsp_box.set_visible(dsp)

    def set_combo(self, keys):
        mods, key = binds.parse(keys)
        self._setting = True
        for m, c in self.mod_checks.items():
            c.set_active(m in mods)
        self.key_entry.set_text(key)
        self._setting = False
        self.combo_changed()

    def current_combo(self):
        mods = {m for m, c in self.mod_checks.items() if c.get_active()}
        key = self.key_entry.get_text().strip()
        return binds.join(mods, key) if key else ""

    def update_combo_label(self):
        combo = self.current_combo()
        self.rec_btn.set_label(("⏺  " + binds.key_label(combo)) if combo else "⏺  Record shortcut")

    def combo_changed(self):
        if getattr(self, "_setting", False):
            return
        self.update_combo_label()
        combo = self.current_combo()
        canon = binds.canonical(combo) if combo else ""
        clash = [i for i in self.items if canon and i.canon == canon and i.enabled and i is not self.editing]
        self.clash = clash
        if clash:
            c = clash[0]
            if c.source == "code":
                self.conflict.set_text(f"Already used by “{c.desc}” (a code bind in binds.lua). Pick another.")
            else:
                self.conflict.set_text(f"Already used by “{c.desc}”. Saving turns that one off.")
        else:
            self.conflict.set_text("")
        self.conflict.set_visible(bool(clash))

    def cancel_edit(self):
        self.stop_recording()
        self.editing = None
        self.stack.set_visible_child_name("detail")
        self.render()

    def save_edit(self):
        combo = self.current_combo()
        if not combo:
            return self.err.set_text("Set a key first.")
        if any(c.source == "code" for c in self.clash):
            return self.err.set_text("That shortcut is taken by a code bind.")
        e = {"keys": combo, "desc": self.desc_entry.get_text().strip(),
             "group": self.group_entry.get_text().strip() or "Other"}
        if self.kind_dsp.get_active():
            e["dsp"] = self.dsp_names[self.dsp_drop.get_selected()]
            arg = self.arg_entry.get_text().strip()
            if arg:
                try:
                    e["arg"] = json.loads(arg)
                except ValueError:
                    try:
                        e["arg"] = json.loads(json.dumps(arg))   # a bare word: use it as a string
                    except ValueError:
                        return self.err.set_text("The argument isn't valid JSON.")
        else:
            cmd = self.cmd_entry.get_text().strip()
            if not cmd:
                return self.err.set_text("Type a command.")
            e["exec"] = cmd
        opts = dict(self.extra_opts)
        for k, c in self.opt.items():
            if c.get_active():
                opts[k] = True
        if combo.lower().split(" + ")[-1].startswith("mouse:"):
            opts["mouse"] = True
        if opts:
            e["opts"] = opts
        if not e["desc"]:
            e["desc"] = e.get("exec", e.get("dsp", "")).split("/")[-1]
        editing, clash = self.editing, [c for c in self.clash if c.source == "file"]

        def change(data):
            lst = data["binds"]
            for c in clash:
                lst[c.index]["enabled"] = False
            if editing == "new":
                # after the last bind of its group, so the file stays grouped
                at = max((n for n, b in enumerate(lst) if b.get("group") == e["group"]), default=len(lst) - 1)
                lst.insert(at + 1, e)
            else:
                if lst[editing.index].get("enabled") is False:
                    e["enabled"] = False
                lst[editing.index] = e
        self.stop_recording()
        if self.commit(change, f"Saved {binds.key_label(combo)}"):
            self.editing = None
            self.stack.set_visible_child_name("detail")
            mods, key = binds.parse(combo)
            self.jump_to_combo(combo)

    def jump_to_combo(self, combo):
        canon = binds.canonical(combo)
        for i in self.items:
            if i.canon == canon:
                self.jump(i)
                return
        self.render()

    def set_enabled(self, it, on):
        if it.enabled == on:
            return

        def change(data):
            b = data["binds"][it.index]
            if on:
                b.pop("enabled", None)
                for o in data["binds"]:   # turning one on turns off whatever had its keys
                    if o is not b and o.get("enabled", True) and binds.canonical(o.get("keys", "")) == it.canon:
                        o["enabled"] = False
            else:
                b["enabled"] = False
        if on and any(i.canon == it.canon and i.source == "code" for i in self.items):
            self.show_toast("A code bind in binds.lua has these keys", undo=False)
            self.render()
            return
        self.commit(change, f"{binds.key_label(it.keys)} turned {'on' if on else 'off'}")

    def delete(self, it):
        def change(data):
            del data["binds"][it.index]
        if self.commit(change, f"Deleted {binds.key_label(it.keys)}"):
            self.editing = None
            self.stack.set_visible_child_name("detail")
            self.render()

    # --- saving ----------------------------------------------------------------------------------
    def commit(self, change, msg):
        try:
            data = binds.load()
            before = copy.deepcopy(data)
            change(data)
            binds.save(data)
        except Exception as ex:  # noqa: BLE001
            self.show_toast(f"Couldn't save: {ex}", undo=False)
            return False
        self.undo_data = before
        self.apply(msg, undo=True)
        return True

    def apply(self, msg, undo):
        hypr("reload")
        errs = hypr("configerrors")
        GLib.timeout_add(250, lambda: self.reload() or False)
        if errs and errs.strip() and errs.strip() != "ok":
            self.show_toast("Saved, but Hyprland reports: " + errs.strip().splitlines()[0][:90], undo=undo)
        else:
            self.show_toast(msg, undo=undo)

    def undo(self):
        if self.undo_data is None:
            return
        try:
            binds.save(self.undo_data)
        except Exception as ex:  # noqa: BLE001
            return self.show_toast(f"Couldn't undo: {ex}", undo=False)
        self.undo_data = None
        self.apply("Undone", undo=False)

    def show_toast(self, msg, undo):
        self.toast_lbl.set_text(msg)
        self.undo_btn.set_visible(undo and self.undo_data is not None)
        self.toast.set_reveal_child(True)
        self.toast_id += 1
        n = self.toast_id
        GLib.timeout_add(6000, lambda: (n == self.toast_id and self.toast.set_reveal_child(False)) and False)

    def on_close(self, *_):
        self.stop_recording()      # never leave Hyprland in the capture submap
        return False
