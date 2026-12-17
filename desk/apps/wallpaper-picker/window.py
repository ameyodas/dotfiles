"""The picker window: search, grid, preview/palette pane, actions and keys (needs GTK)."""
import os
import random
import shutil
import subprocess
import threading
import time

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from library import (CACHE, EXTS, ROTATE, WALLS, apply_wallpaper, current_path, load_state, pretty,
                      save_state, set_rotate, wallpapers)
from theme_css import LayerCard, key_hints, popover_menu
from tiles import PREVIEW, THUMB, Card, cache_path, cover_jpeg


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Wallpapers")
        self.app = app
        self.add_css_class("wp")
        self.state = load_state()
        self.cards = {}
        self.palette_timer = 0
        self.palette_req = 0
        self.armed_remove = 0
        self.only_favs = False

        root = Gtk.Box()
        self.set_child(root)
        # a card like Spotlight: rises in at the keyboard spot, a click outside closes it
        self.card = LayerCard(self, "wallpapers", app, (1120, 660), on_outside=self.cancel)
        self.card.wrap()

        # ── left: search, filters, grid
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        side.add_css_class("side")
        root.append(side)
        top = Gtk.Box(spacing=10, margin_start=14, margin_end=14, margin_top=14)
        self.search = Gtk.SearchEntry(placeholder_text="Search wallpapers…", hexpand=True)
        self.search.add_css_class("search")
        self.search.set_key_capture_widget(self)
        self.search.connect("search-changed", lambda *_: self.flow.invalidate_filter())
        top.append(self.search)
        chips = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        chips.add_css_class("chips")
        self.chip_all = Gtk.ToggleButton(label="All", active=True)
        self.chip_fav = Gtk.ToggleButton(label="Favorites", group=self.chip_all)
        self.chip_fav.connect("toggled", self.on_chip)
        chips.append(self.chip_all)
        chips.append(self.chip_fav)
        top.append(chips)
        side.append(top)

        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.flow = Gtk.FlowBox(min_children_per_line=3, max_children_per_line=3, homogeneous=True,
                                row_spacing=4, column_spacing=4, valign=Gtk.Align.START,
                                selection_mode=Gtk.SelectionMode.SINGLE,
                                margin_start=10, margin_end=10, margin_bottom=6)
        self.flow.set_activate_on_single_click(False)
        self.flow.set_filter_func(self.filter)
        self.flow.connect("selected-children-changed", self.on_select)
        self.flow.connect("child-activated", lambda *_: self.apply())
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)     # right-click a wallpaper: its actions
        right.connect("released", lambda _g, _n, x, y: self.menu_for(self.flow.get_child_at_pos(int(x), int(y))))
        self.flow.add_controller(right)
        self.menu = None
        scroller.set_child(self.flow)
        side.append(scroller)

        foot = Gtk.Box(spacing=8, margin_start=18, margin_end=12, margin_bottom=12)
        self.count = Gtk.Label(xalign=0, hexpand=True)
        self.count.add_css_class("count")
        foot.append(self.count)
        add = Gtk.Button(label="Add", tooltip_text="Add a wallpaper")
        add.add_css_class("pill")
        add_pop = self.add_menu()
        add_pop.set_parent(add)
        add.connect("clicked", lambda *_: add_pop.popup())
        foot.append(add)
        folder = Gtk.Button(label="Open folder")
        folder.add_css_class("pill")
        folder.connect("clicked", lambda *_: subprocess.Popen(["dolphin", WALLS], start_new_session=True))
        foot.append(folder)
        side.append(foot)

        # ── right: preview, palette, actions
        det = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=400)
        det.add_css_class("detail")
        root.append(det)
        self.big = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True,
                               width_request=364, height_request=205)
        self.big.add_css_class("big")
        self.big.set_overflow(Gtk.Overflow.HIDDEN)
        det.append(self.big)
        head = Gtk.Box(spacing=8)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.title = Gtk.Label(xalign=0, ellipsize=3)
        self.title.add_css_class("title")
        self.meta = Gtk.Label(xalign=0)
        self.meta.add_css_class("meta")
        names.append(self.title)
        names.append(self.meta)
        head.append(names)
        self.fav_btn = Gtk.Button(label="\ueb2e", tooltip_text="Favourite (Ctrl+D)", valign=Gtk.Align.CENTER)
        self.fav_btn.add_css_class("icon")
        self.fav_btn.connect("clicked", lambda *_: self.toggle_fav())
        head.append(self.fav_btn)
        self.rm_btn = Gtk.Button(label="\ueb41", tooltip_text="Remove (moves it to the Trash)", valign=Gtk.Align.CENTER)
        self.rm_btn.add_css_class("icon")
        self.rm_btn.add_css_class("danger")
        self.rm_btn.connect("clicked", lambda *_: self.remove())
        head.append(self.rm_btn)
        det.append(head)

        sec = Gtk.Label(label="PALETTE", xalign=0)
        sec.add_css_class("section")
        det.append(sec)
        self.swatches = Gtk.Box(spacing=6, homogeneous=True)
        self.swatch_css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.swatch_css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
        for i in range(8):
            s = Gtk.Box()
            s.add_css_class("swatch")
            s.add_css_class(f"sw{i}")
            self.swatches.append(s)
        det.append(self.swatches)

        rot = Gtk.Box(spacing=10, margin_top=6)
        rl = Gtk.Label(label="Auto-rotate", xalign=0, hexpand=True)
        rl.add_css_class("meta")
        rot.append(rl)
        self.rotate = Gtk.DropDown.new_from_strings([lbl for _k, lbl in ROTATE])
        keys = [k for k, _l in ROTATE]
        self.rotate.set_selected(keys.index(self.state["rotate"]) if self.state["rotate"] in keys else 0)
        self.rotate.connect("notify::selected", self.on_rotate)
        rot.append(self.rotate)
        det.append(rot)
        note = Gtk.Label(xalign=0, wrap=True)
        note.add_css_class("hint")
        note.set_text("Rotates through your favourites when you have two or more, otherwise all wallpapers.")
        det.append(note)

        spacer = Gtk.Box(vexpand=True)
        det.append(spacer)
        acts = Gtk.Box(spacing=8, homogeneous=True)
        shuf = Gtk.Button(label="Shuffle", tooltip_text="Preview a random one (Ctrl+R)")
        shuf.add_css_class("pill")
        shuf.connect("clicked", lambda *_: self.shuffle())
        self.apply_btn = Gtk.Button(label="Apply")
        self.apply_btn.add_css_class("pill")
        self.apply_btn.add_css_class("primary")
        self.apply_btn.connect("clicked", lambda *_: self.apply())
        acts.append(shuf)
        acts.append(self.apply_btn)
        det.append(acts)
        hint = Gtk.Label(label=key_hints("Enter", "apply", "Ctrl+D", "favourite", "Ctrl+R", "shuffle",
                                    "right-click", "more", "Esc", "close"), xalign=0.5)
        hint.add_css_class("hint")
        det.append(hint)

        keys_ctl = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys_ctl.connect("key-pressed", self.on_key)
        self.add_controller(keys_ctl)
        self.connect("close-request", self.on_close)

    # ── building / refreshing the grid
    def add_menu(self):
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4, margin_bottom=4)
        for label, cb in (("From a file…", self.add_from_file), ("From the clipboard image", self.add_from_clipboard)):
            b = Gtk.Button(label=label, has_frame=False)
            b.connect("clicked", lambda _b, cb=cb: (pop.popdown(), cb()))
            box.append(b)
        pop.set_child(box)
        return pop

    def refresh(self, select=None):
        names = wallpapers()
        for name in list(self.cards):
            if name not in names:
                self.flow.remove(self.cards.pop(name))
        for name in names:
            if name not in self.cards:
                card = Card(name)
                self.cards[name] = card
                self.flow.append(card)
        # keep the grid in name order
        for i, name in enumerate(names):
            card = self.cards[name]
            if card.get_index() != i:
                self.flow.remove(card)
                self.flow.insert(card, i)
        self.update_badges()
        self.flow.invalidate_filter()
        self.count.set_text(f"{len(names)} wallpapers · dotfiles/wallpapers")
        threading.Thread(target=self.make_thumbs, args=(names,), daemon=True).start()
        target = select or os.path.basename(current_path())
        if target in self.cards:
            self.flow.select_child(self.cards[target])
            GLib.idle_add(self.focus_selected)
        elif names:
            self.flow.select_child(self.cards[names[0]])

    def make_thumbs(self, names):
        os.makedirs(os.path.join(CACHE, "thumb"), exist_ok=True)
        os.makedirs(os.path.join(CACHE, "big"), exist_ok=True)
        for name in names:
            t = cover_jpeg(os.path.join(WALLS, name), cache_path(name, "thumb"), THUMB)
            GLib.idle_add(self._set_thumb, name, t)

    def _set_thumb(self, name, path):
        if name in self.cards:
            self.cards[name].set_thumb(path)
        return False

    def update_badges(self):
        cur = os.path.basename(current_path())
        favs = set(self.state["favorites"])
        for name, card in self.cards.items():
            card.now.set_visible(name == cur)
            card.star.set_visible(name in favs)

    def filter(self, child):
        if self.only_favs and child.name not in self.state["favorites"]:
            return False
        q = self.search.get_text().strip().lower()
        return not q or q in pretty(child.name).lower() or q in child.name.lower()

    def on_chip(self, *_):
        self.only_favs = self.chip_fav.get_active()
        self.flow.invalidate_filter()

    # ── selection -> preview pane + palette
    def selected(self):
        sel = self.flow.get_selected_children()
        return sel[0].name if sel else None

    def on_select(self, *_):
        name = self.selected()
        if not name:
            return
        path = os.path.join(WALLS, name)
        self.title.set_text(pretty(name))
        try:
            _f, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
            size = os.path.getsize(path) / 1e6
            self.meta.set_text(f"{w} × {h} · {size:.1f} MB · {os.path.splitext(name)[1][1:].upper()}")
        except (GLib.Error, OSError, TypeError):
            self.meta.set_text("")
        self.fav_btn.set_label("\ueb2e")
        (self.fav_btn.add_css_class if name in self.state["favorites"] else self.fav_btn.remove_css_class)("on")
        self.rm_btn.set_sensitive(path != current_path())
        self.disarm()
        big = cache_path(name, "big")
        if os.path.exists(big):
            self.big.set_filename(big)
        else:
            self.big.set_filename(cache_path(name, "thumb") if os.path.exists(cache_path(name, "thumb")) else None)
            threading.Thread(target=lambda: GLib.idle_add(self._set_big, name, cover_jpeg(path, big, PREVIEW)),
                             daemon=True).start()
        self.palette_req += 1
        if self.palette_timer:
            GLib.source_remove(self.palette_timer)
        self.palette_timer = GLib.timeout_add(200, self._palette_now, path)

    def _set_big(self, name, path):
        if self.selected() == name and path:
            self.big.set_filename(path)
        return False

    def make_palette(self, path, req):
        try:
            import pywal
            import io
            import contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                cols = pywal.colors.get(path)
            c = cols["colors"]
            hexes = [c[f"color{i}"] for i in (1, 2, 3, 4, 5, 6)] + [cols["special"]["background"], cols["special"]["foreground"]]
        except Exception:
            hexes = None
        GLib.idle_add(self._set_palette, hexes, req)

    def _set_palette(self, hexes, req):
        if req != self.palette_req:
            return False
        if not hexes:
            css = "".join(f".sw{i} {{ background: alpha(@foreground, 0.08); }}" for i in range(8))
        else:
            css = "".join(f".sw{i} {{ background: {h}; border: 1px solid alpha(#ffffff, 0.10); }}"
                          for i, h in enumerate(hexes))
        self.swatch_css.load_from_string(css)
        for i, s in enumerate(self.swatches):
            s.set_tooltip_text(hexes[i] if hexes else "working…")
        return False

    def _palette_now(self, path):
        self.palette_timer = 0
        req = self.palette_req          # palette only once the selection settles (not on every arrow press)
        threading.Thread(target=self.make_palette, args=(path, req), daemon=True).start()
        return False

    # ── actions
    def apply(self):
        name = self.selected()
        if not name:
            return
        path = os.path.join(WALLS, name)
        apply_wallpaper(path)
        self.hide_window()

    def cancel(self):
        self.hide_window()

    def hide_window(self):
        if self.palette_timer:
            GLib.source_remove(self.palette_timer)
            self.palette_timer = 0
        self.card.hide()

    def on_close(self, *_):
        self.hide_window()
        return True

    def shuffle(self):
        visible = [n for n, c in self.cards.items() if self.filter(c) and n != self.selected()]
        if visible:
            name = random.choice(visible)
            self.flow.select_child(self.cards[name])
            self.cards[name].grab_focus()

    def menu_for(self, card):
        """Right-click (or the Menu key) on a wallpaper: every action, with its key."""
        if card is None:
            return
        self.flow.select_child(card)
        fav = card.name in self.state["favorites"]
        self.menu = popover_menu(card, [
            ("\uea5e", "Use as wallpaper", self.apply, "Enter"),
            ("\ued62" if fav else "\ueb2e", "Remove from favourites" if fav else "Add to favourites",
             self.toggle_fav, "Ctrl+D"),
            # picked from the menu it's already the second, deliberate step: no "press again" here
            ("\ueb41", "Move to Trash", lambda: (setattr(self, "armed_remove", time.monotonic()), self.remove()),
             "Delete", True) if os.path.join(WALLS, card.name) != current_path() else None,
        ])
        self.menu.connect("closed", lambda *_: setattr(self, "menu", None))

    def toggle_fav(self):
        name = self.selected()
        if not name:
            return
        favs = self.state["favorites"]
        favs.remove(name) if name in favs else favs.append(name)
        save_state(self.state)
        self.update_badges()
        (self.fav_btn.add_css_class if name in favs else self.fav_btn.remove_css_class)("on")
        self.flow.invalidate_filter()

    def disarm(self):
        self.armed_remove = 0
        self.rm_btn.remove_css_class("armed")
        self.rm_btn.set_tooltip_text("Remove (moves it to the Trash)")

    def remove(self):
        name = self.selected()
        if not name or os.path.join(WALLS, name) == current_path():
            return
        if time.monotonic() - self.armed_remove > 4:          # first press arms, second removes
            self.armed_remove = time.monotonic()
            self.rm_btn.add_css_class("armed")
            self.rm_btn.set_tooltip_text("Click again to move it to the Trash")
            GLib.timeout_add_seconds(4, lambda: (self.disarm(), False)[1])
            return
        idx = self.cards[name].get_index()
        try:
            Gio.File.new_for_path(os.path.join(WALLS, name)).trash(None)
        except GLib.Error:
            return
        if name in self.state["favorites"]:
            self.state["favorites"].remove(name)
            save_state(self.state)
        self.refresh()
        nxt = self.flow.get_child_at_index(max(0, idx - 1))
        if nxt:
            self.flow.select_child(nxt)
        subprocess.Popen(["notify-send", "-a", "Wallpapers", "-i", "user-trash", "-t", "2500",
                          "Wallpaper moved to the Trash", pretty(name)])

    def add_file(self, src):
        os.makedirs(WALLS, exist_ok=True)
        name = os.path.basename(src)
        dst = os.path.join(WALLS, name)
        if os.path.exists(dst) and not os.path.samefile(src, dst):
            base, ext = os.path.splitext(name)
            dst = os.path.join(WALLS, f"{base}-{int(time.time())}{ext}")
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
        self.refresh(select=os.path.basename(dst))

    def add_from_file(self):
        dlg = Gtk.FileDialog(title="Add a wallpaper")
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        for e in EXTS:
            flt.add_suffix(e[1:])
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dlg.set_filters(store)

        def done(d, res):
            self.card.show()                              # back, now that the chooser has closed
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            if f and f.get_path():
                self.add_file(f.get_path())
        # the chooser is a normal window: the card sits above windows and holds the keyboard, so
        # it steps aside while the chooser is open
        self.card.hide()
        dlg.open(None, None, done)

    def add_from_clipboard(self):
        types = subprocess.run(["wl-paste", "--list-types"], capture_output=True, text=True).stdout.split()
        mime = next((t for t in ("image/png", "image/jpeg", "image/webp") if t in types), None)
        if not mime:
            subprocess.Popen(["notify-send", "-a", "Wallpapers", "-i", "dialog-information", "-t", "2500", "No image on the clipboard"])
            return
        ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}[mime]
        dst = os.path.join(WALLS, time.strftime(f"Pasted %Y-%m-%d %H-%M-%S{ext}"))
        with open(dst, "wb") as f:
            f.write(subprocess.run(["wl-paste", "-t", mime], capture_output=True).stdout)
        self.refresh(select=os.path.basename(dst))

    def on_rotate(self, *_):
        key = ROTATE[self.rotate.get_selected()][0]
        self.state["rotate"] = key
        save_state(self.state)
        set_rotate(key)

    def on_key(self, _ctl, keyval, _code, mods):
        ctrl = mods & Gdk.ModifierType.CONTROL_MASK
        if self.menu is not None:                          # the menu handles its own keys
            return False
        if keyval == Gdk.KEY_Menu or (keyval == Gdk.KEY_F10 and mods & Gdk.ModifierType.SHIFT_MASK):
            sel = self.flow.get_selected_children()
            self.menu_for(sel[0] if sel else None)
            return True
        if keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
            else:
                self.cancel()
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.apply()
            return True
        if ctrl and keyval in (Gdk.KEY_d, Gdk.KEY_D):
            self.toggle_fav()
            return True
        if ctrl and keyval in (Gdk.KEY_r, Gdk.KEY_R):
            self.shuffle()
            return True
        if keyval == Gdk.KEY_Delete:
            self.remove()
            return True
        step = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1, Gdk.KEY_Up: -3, Gdk.KEY_Down: 3}.get(keyval)
        if step:
            self.move(step)              # arrows always drive the grid, wherever focus is
            return True
        return False

    def move(self, step):
        visible, i = [], 0
        while (child := self.flow.get_child_at_index(i)) is not None:
            if self.filter(child):
                visible.append(child)
            i += 1
        if not visible:
            return
        sel = self.flow.get_selected_children()
        cur = visible.index(sel[0]) if sel and sel[0] in visible else -1
        nxt = visible[max(0, min(len(visible) - 1, cur + step))] if cur >= 0 else visible[0]
        self.flow.select_child(nxt)
        nxt.grab_focus()                 # also scrolls it into view

    def open(self):
        self.state = load_state()
        self.search.set_text("")
        self.chip_all.set_active(True)
        self.refresh()
        self.card.show()
        GLib.timeout_add(60, self.focus_selected)      # arrows work straight away

    def focus_selected(self):
        sel = self.flow.get_selected_children()
        if sel:
            sel[0].grab_focus()
        return False
