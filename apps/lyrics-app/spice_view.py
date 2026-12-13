"""Explicit, reversible Spicetify controls. The manager never starts Spotify."""

from gi.repository import Gtk, GLib
import threading
from configparser import Error
from spice import Client, Selection, ini
from integrations import theme_zip, palette_snapshot


class Manager(Gtk.Window):
    def __init__(self, owner, client=None):
        super().__init__(
            title="Spicetify manager",
            transient_for=owner,
            modal=True,
            default_width=600,
            default_height=670,
        )
        self.client = c = client or Client()
        self.schemes = palette_snapshot(owner)
        self.owner = owner
        self.busy = False
        self.connect("close-request", lambda *_: self.busy)
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_start=22,
            margin_end=22,
            margin_top=22,
            margin_bottom=22,
        )
        self.set_child(box)

        def label(text):
            return Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=60)

        header = label(
            "SPOTIFY   /   "
            + c.kind.upper()
            + "   ·   "
            + (c.version or "Version unknown")
        )
        header.add_css_class("badge")
        box.append(header)
        box.append(label(str(c.root)))
        self.profile = label("")
        box.append(self.profile)
        box.append(
            label(
                "Client changes may conflict with Spotify’s terms. Only use themes and add-ons you trust. Their code can run inside Spotify. Spicetify may contact GitHub for its CSS map."
            )
        )
        self.controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll = Gtk.ScrolledWindow(
            vexpand=True, min_content_height=205, hscrollbar_policy=Gtk.PolicyType.NEVER
        )
        scroll.set_child(self.controls)
        box.append(scroll)
        try:
            saved = c.profile()
        except (ValueError, OSError):
            saved = {}
        pack = owner.library[owner.pack].get("spotify", {})
        if not isinstance(pack, dict):
            pack = {}
        themes = ["Halo"] + [s for s in c.themes if s != "Halo"]
        selected = saved.get("theme", pack.get("spicetify_theme"))
        self.theme = Gtk.DropDown.new_from_strings(themes)
        self.theme.set_selected(themes.index(selected) if selected in themes else 0)
        self.scheme = Gtk.DropDown()
        self.swatch = Gtk.DrawingArea(content_height=65)
        self.swatch.set_draw_func(self.draw)
        self.scheme.connect("notify::selected", lambda *_: self.swatch.queue_draw())

        def row(title, control):
            line = Gtk.Box(spacing=8)
            name = label(title)
            name.set_hexpand(True)
            line.append(name)
            line.append(control)
            self.controls.append(line)

        row("Theme", self.theme)
        row("Colour scheme", self.scheme)
        self.controls.append(self.swatch)
        self.theme.connect("notify::selected", self.reload)
        preferred = (
            saved.get("scheme")
            or pack.get("color_scheme")
            or owner.scene.replace(" ", "-")
        )
        self.reload(prefer="Album" if preferred == "dynamic" else preferred)
        if getattr(owner, "pixels", None):
            self.controls.append(
                label(
                    "Album captures the current cover colours. Changing tracks won’t reapply Spotify."
                )
            )
        self.checks = {}
        for group, items, key in [
            ("Apps", c.apps, "custom_apps"),
            ("Extensions", c.extensions, "extensions"),
        ]:
            selected = saved.get(group.lower(), c.configured(key))
            choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            toggles = {}
            for name in items:
                check = Gtk.CheckButton(
                    label=(
                        "Halo Tide · playback ribbon"
                        if name == "halo-tide.js"
                        else name
                    ),
                    active=name in selected,
                )
                choices.append(check)
                toggles[name] = check
            self.checks[group] = toggles
            fold = Gtk.Expander()

            def refresh(*_, w=fold, g=group, options=toggles):
                w.set_label(
                    f"{g}   ·   {sum(t.get_active() for t in options.values())} of {len(options)} enabled"
                )

            for check in toggles.values():
                check.connect("toggled", refresh)
            refresh()
            fold.set_expanded(group == "Apps")
            fold.set_child(choices)
            self.controls.append(fold)
        self.controls.append(
            label(
                "The test uses a temporary copy. Applying replaces the app files and saves the first original beside them. Your usual Spicetify configuration stays separate. Quit Spotify before applying or restoring."
            )
        )
        self.note = label("")
        box.append(self.note)
        actions = Gtk.Box(spacing=8, homogeneous=True)
        self.actions = {}
        for key, title in [
            ("test", "Test build"),
            ("apply", "Back up & apply"),
            ("restore", "Restore"),
        ]:
            btn = Gtk.Button(label=title)
            btn.connect("clicked", lambda _, action=key: self.ask(action))
            actions.append(btn)
            self.actions[key] = btn
        box.append(actions)
        self.refresh()

    def refresh(self):
        c = self.client
        try:
            saved = c.profile()
            if saved.get("version") and saved["version"] != c.get_version():
                self.profile.set_text(
                    "Spotify has updated. Reapply to archive the old backup and save the new original."
                )
            elif saved:
                self.profile.set_text(
                    "Applied via Halo · " + saved["theme"] + " / " + saved["scheme"]
                )
            else:
                self.profile.set_text(
                    "Spicetify configuration · "
                    + (c.settings.get("current_theme") or "Default")
                )
        except (KeyError, ValueError, OSError):
            self.profile.set_text("Could not read the previous Halo profile.")
        for key, button in self.actions.items():
            reason = ""
            try:
                c.check(write=key != "test", restore=key == "restore")
                if key == "restore" and not c.original.is_dir():
                    reason = "No original saved by Halo."
            except (ValueError, OSError) as error:
                reason = str(error)
            button.set_sensitive(not reason)
            button.set_tooltip_text(reason or None)
            if reason and key == "apply":
                self.note.set_text(reason)

    def reload(self, *_, prefer=None):
        theme = self.theme.get_selected_item().get_string()
        if theme == "Halo":
            self.palettes = {
                k.replace(" ", "-"): [c[1:] for c in v] for k, v in self.schemes.items()
            }
        else:
            try:
                source = ini(self.client.themes[theme] / "color.ini")
                self.palettes = {
                    name: [
                        source[name].get(k, "").strip("#")
                        for k in ("button", "main", "sidebar")
                    ]
                    for name in source.sections()
                }
            except (OSError, Error, ValueError):
                self.palettes = {}
        names = list(self.palettes)
        self.scheme.set_model(Gtk.StringList.new(names))
        if names:
            self.scheme.set_selected(names.index(prefer) if prefer in names else 0)
        self.swatch.queue_draw()

    def draw(self, _, cr, w, h):
        from motion import gradient, ink, dot, halo
        import re

        item = self.scheme.get_selected_item()
        if not item:
            return
        colors = self.palettes.get(item.get_string(), [])
        if not colors or not all(re.fullmatch("[a-fA-F0-9]{6}", v) for v in colors):
            return
        color, first, last = colors
        cr.set_source(gradient(0, 0, w, h, first, last))
        cr.paint()
        halo(cr, 35, h / 2, 64, 54, color, 0.45)
        ink(cr, color)
        dot(cr, 35, h / 2, 18)
        ink(cr, last)
        cr.move_to(31, h / 2 - 7)
        cr.rel_line_to(11, 7)
        cr.rel_line_to(-11, 7)
        cr.fill()
        cr.set_line_width(4)
        cr.set_line_cap(1)
        for end, col in [(w - 25, "717786"), (w * 0.58, color)]:
            ink(cr, col)
            cr.move_to(76, h / 2)
            cr.line_to(end, h / 2)
            cr.stroke()
        dot(cr, w * 0.58, h / 2, 6)

    def selection(self):
        def enabled(group):
            return tuple(n for n, b in self.checks[group].items() if b.get_active())

        choice = self.scheme.get_selected_item()
        if not choice:
            raise ValueError("Select a theme with a valid colour scheme.")
        return Selection(
            self.theme.get_selected_item().get_string(),
            choice.get_string(),
            enabled("Extensions"),
            enabled("Apps"),
        )

    def ask(self, action):
        if self.busy:
            return
        try:
            plan = None if action == "restore" else self.selection()
        except ValueError as exc:
            self.note.set_text(str(exc))
            return
        if action == "test":
            self.run_job(action, plan)
            return
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            text="Restore Spotify?"
            if not plan
            else "Modify this Spotify installation?",
        )
        details = (
            "Restore the exact app files from before the first Halo apply."
            if not plan
            else f"Apply {plan.theme} / {plan.scheme}. This may conflict with Spotify’s terms.\n\nApps · {', '.join(plan.apps) or 'none'}\nExtensions · {', '.join(plan.extensions) or 'none'}\n\nOnly these customizations will be included. The first original is kept in .halo-original."
        )
        if plan:
            try:
                old = self.client.profile()
                if old and old.get("version") != self.client.version:
                    details += "\nThe prior backup will be archived in .halo-previous-* and the new version saved separately."
            except (OSError, ValueError):
                dialog.destroy()
                self.note.set_text("Cannot read the prior backup.")
                return
        dialog.set_property("secondary-text", f"{self.client.active}\n\n{details}")
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button(
            "Restore" if not plan else "Back up and apply", Gtk.ResponseType.ACCEPT
        )
        dialog.set_default_response(Gtk.ResponseType.CANCEL)

        def response(d, r):
            d.destroy()
            if r == Gtk.ResponseType.ACCEPT:
                self.run_job(action, plan)

        dialog.connect("response", response)
        dialog.present()

    def run_job(self, action, plan):
        self.busy = True
        self.controls.set_sensitive(False)
        for b in self.actions.values():
            b.set_sensitive(False)
        self.note.set_text(
            "Restoring original files…"
            if not plan
            else "Preparing and verifying a private copy…"
        )

        def finish(result):
            self.busy = False
            self.controls.set_sensitive(True)
            self.refresh()
            self.owner.monitor_spotify()
            self.note.set_text(result)
            return False

        def work():
            try:
                result = (
                    self.client.restore()
                    if not plan
                    else self.client.prepare(
                        plan, theme_zip(self.schemes), action == "apply"
                    )
                )
            except Exception as exc:
                result = str(exc)
            GLib.idle_add(finish, result)

        threading.Thread(target=work, daemon=False).start()
