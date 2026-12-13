"""Timed lyric layouts. Song strings are always treated as plain text."""

from gi.repository import Gtk, GLib, Pango
from desktop import save
from chooser import Audition
from stage import button
from kinetic import KINETIC, render

FACES = [
    "Sans",
    "Ubuntu Sans",
    "Inter",
    "DejaVu Sans",
    "Noto Serif",
    "URW Gothic",
    "Monospace",
]

STYLES = {
    "Stage": "",
    "Messages": "background:alpha(@tint,.18);border-radius:22px 22px 5px 22px;padding:10px 18px;",
    "Marquee": "font-weight:900;letter-spacing:1.6px;text-shadow:0 3px 9px alpha(@tint,.55);",
    "Book": "font-family:serif;font-weight:normal;font-style:italic;",
    "Signal": "font-family:monospace;font-weight:600;background:#0b1321;border-left:4px solid @tint;padding:10px 16px;",
    "Spotlight": "font-weight:900;text-shadow:0 0 22px @tint;",
    "Subtitles": "font-weight:700;background:rgba(0,0,0,.76);padding:7px 16px;border-radius:8px;",
    "Duet": "padding:4px 16px;border-left:3px solid @tint;border-right:3px solid @tint;",
    "Letterpress": "font-family:serif;letter-spacing:1.2px;font-weight:900;text-shadow:2px 3px #04040b;",
    "Underline": "border-bottom:3px solid @tint;padding-bottom:8px;",
    "Outline": "border:1px solid alpha(@tint,.6);border-radius:32px;padding:10px 20px;",
    "Typewriter": "font-family:monospace;font-size:25px;letter-spacing:0;",
    "Solo": "font-weight:900;letter-spacing:-1px;",
}


STYLES.update(dict.fromkeys(KINETIC, ""))


class LyricsView:
    def init_layouts(self):
        self.annotation = Gtk.Label(
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=48,
            visible=False,
        )
        self.annotation.add_css_class("side")
        self.badge.get_parent().insert_child_after(self.annotation, self.rows[1])
        self.kinetic = Gtk.DrawingArea(content_height=168, vexpand=True)
        self.kinetic.set_draw_func(lambda _, c, w, h: render(self, c, w, h))
        self.badge.get_parent().insert_child_after(self.kinetic, self.badge)
        self.layout = self.config.get("layout", "Stage")
        if self.layout not in STYLES:
            self.layout = "Stage"
        self.awake_cookie = 0
        self.mini = None
        self.mode_button = Gtk.MenuButton(
            icon_name="format-text-bold-symbolic", tooltip_text="Lyric styles · L"
        )
        self.header.insert_child_after(self.mode_button, self.scene_menu)
        pop = Gtk.Popover()
        self.mode_button.set_popover(pop)
        grid = Gtk.Grid(
            row_spacing=6, column_spacing=6, column_homogeneous=True, hexpand=True
        )
        sc = Gtk.ScrolledWindow(min_content_width=426, min_content_height=380)
        sc.set_child(grid)
        self.audition = Audition(self, pop, STYLES, sc)
        self.layout_buttons = {}
        for i, style in enumerate(STYLES):
            pick = Gtk.Button(label=style)
            pick.connect("clicked", lambda _, name=style: self.set_layout(name))
            hover = Gtk.EventControllerMotion()
            hover.connect("enter", lambda *_, n=style: self.audition.select(n))
            pick.add_controller(hover)
            self.layout_buttons[style] = pick
            grid.attach(pick, i % 3, i // 3, 1, 1)
        small = button(
            "view-restore-symbolic", "Open mini player · Ctrl+M", self.open_mini
        )
        grid.attach(small, 0, 9, 1, 1)
        sing = Gtk.Button(label="Karaoke · K")
        sing.connect("clicked", self.toggle_karaoke)
        grid.attach(sing, 1, 9, 1, 1)
        pin = button("starred-symbolic", "Pin or unpin current style", self.pin)
        grid.attach(pin, 2, 9, 1, 1)
        self.pin_row = Gtk.Box(spacing=4)
        grid.attach(self.pin_row, 0, 10, 3, 1)
        self.refresh_pins()

    def pin(self, *_):
        self.toggle_pin(self.layout)

    def toggle_pin(self, name):
        pinned = list(self.config.get("pinned", []))
        if name in pinned:
            pinned.remove(name)
        else:
            pinned.append(name)
        self.config["pinned"] = pinned
        self.panel_action.set_state(GLib.Variant("as", pinned))
        save(self.config)
        self.refresh_pins()

    def refresh_pins(self):
        while self.pin_row.get_first_child():
            self.pin_row.remove(self.pin_row.get_first_child())
        pinned = self.config.get("pinned", [])
        for name, pick in self.layout_buttons.items():
            pick.set_label(("★ " if name in pinned else "") + name)
        for name in pinned:
            if name not in STYLES:
                continue
            b = Gtk.Button(label=name)
            b.connect("clicked", lambda _, n=name: self.set_layout(n))
            self.pin_row.append(b)

    def configure_type(self, row):
        face = Gtk.DropDown.new_from_strings(FACES)
        face.set_selected(FACES.index(self.config.get("face", "Sans")))
        face.connect(
            "notify::selected",
            lambda btn, _: self.change("face", FACES[btn.get_selected()]),
        )
        row("Typeface", face)
        size = Gtk.SpinButton.new_with_range(70, 160, 5)
        size.set_value(self.config.get("text_scale", 100))
        size.connect(
            "value-changed",
            lambda btn: self.change("text_scale", btn.get_value_as_int()),
        )
        row("Lyric size (%)", size)
        reset = Gtk.Button(label="Reset type")
        reset.connect("clicked", lambda *_: (size.set_value(100), face.set_selected(0)))
        row("Typography", reset)
        custom = Gtk.Switch(active=bool(self.config.get("lyric_colors")))
        custom.connect(
            "notify::active",
            lambda btn, _: self.change("lyric_colors", btn.get_active()),
        )
        row("Custom lyric colours", custom)
        from gi.repository import Gdk

        for key, title, default in [
            ("lyric_main", "Current line", "#ffffff"),
            ("lyric_high", "Sung words", "#94ffdd"),
            ("lyric_dim", "Other lines", "#c4c2d5"),
        ]:
            rgba = Gdk.RGBA()
            rgba.parse(self.config.get(key, default))
            pick = Gtk.ColorButton(rgba=rgba, use_alpha=False)
            pick.connect("color-set", self.pick_color, key, custom)
            row(title, pick)

        def clear(*_):
            for key in ("lyric_main", "lyric_dim", "lyric_high"):
                self.config.pop(key, None)
            self.change("lyric_colors", False)
            self.settings()

        clear_colors = Gtk.Button(label="Reset colours")
        clear_colors.connect("clicked", clear)
        row("Album defaults", clear_colors)

    def set_layout(self, name):
        self.layout = name
        self.config["layout"] = name
        save(self.config)
        self.mode_button.popdown()
        self.index = None
        self.render_theme()
        self.tick()

    def layout_css(self):
        for name, pick in self.layout_buttons.items():
            if name == self.layout:
                pick.add_css_class("primary")
            else:
                pick.remove_css_class("primary")
        canvas = (
            self.layout in KINETIC
            and bool(getattr(self, "lines", None))
            and not self.expanded
            and (self.demo or not self.config.get("hide"))
        )
        self.kinetic.set_visible(canvas)
        if canvas:
            self.kinetic.queue_draw()
        only = self.layout in ("Solo", "Subtitles", "Spotlight")
        for i, row in enumerate(self.rows):
            row.set_valign(Gtk.Align.CENTER)
            if canvas or (only and i != 1):
                row.set_visible(False)
        self.place_lines()
        extra = ""
        if self.layout == "Messages":
            extra = ".side{background:rgba(255,255,255,.08);padding:8px 15px;border-radius:18px 18px 18px 4px;}"
        if self.layout == "Solo":
            extra = ".current{font-size:46px;}"
        if self.config.get("lyric_colors") and not self.config.get("contrast"):
            extra += f""".current {{color:{self.config.get("lyric_main", "#ffffff")};}} .side {{color:{self.config.get("lyric_dim", "#c4c2d5")};}}"""
        return (
            ".current{" + STYLES[self.layout].replace("@tint", self.color) + "}" + extra
        )

    def show_annotation(self):
        notes = []
        if (
            self.lines
            and self.index is not None
            and 0 <= self.index < len(self.lines)
            and not self.expanded
            and not self.config.get("hide")
        ):
            line = self.lines[self.index]
            notes = [
                line[k]
                for k in ("romanization", "translation")
                if self.config.get(k) and line.get(k)
            ]
        content = "\n".join(notes)
        if self.annotation.get_text() != content:
            self.annotation.set_text(content)
        self.annotation.set_visible(bool(notes))

    def place_lines(self):
        for j, row in enumerate(self.rows):
            if self.layout in ("Messages", "Duet"):
                left = ((getattr(self, "index", 0) or 0) + j) % 2 == 0
                pos = (self.index or 0) + j - 1
                if (
                    self.layout == "Duet"
                    and not self.demo
                    and len(getattr(self, "voices", ())) > 1
                    and 0 <= pos < len(self.lines)
                ):
                    left = self.lines[pos].get("voice") == min(self.voices)
                row.set_halign(Gtk.Align.START if left else Gtk.Align.END)
                row.set_justify(
                    Gtk.Justification.LEFT if left else Gtk.Justification.RIGHT
                )
            elif self.layout in ("Signal", "Typewriter"):
                row.set_halign(Gtk.Align.START)
                row.set_justify(Gtk.Justification.LEFT)
            else:
                row.set_halign(Gtk.Align.CENTER)
                row.set_justify(Gtk.Justification.CENTER)

    def highlight(self, words, seconds):
        spans = []
        high = (
            self.config.get("lyric_high", "#94ffdd")
            if self.config.get("lyric_colors") and not self.config.get("contrast")
            else self.color
        )
        for word in words:
            start, end = word["start_ms"], word["end_ms"]
            token = word["text"]
            fraction = (seconds * 1000 - start) / max(1, end - start)
            n = 0 if fraction < 0 else len(token)
            if self.motion() and 0 <= fraction < 1 and token.isascii():
                n = min(len(token), int(fraction * len(token)) + 1)
            sung = GLib.markup_escape_text(token[:n])
            future = GLib.markup_escape_text(token[n:])
            attrs = ""
            if 0 <= fraction < 1:
                if self.layout in ("Underline", "Signal"):
                    attrs = ' underline="single"'
                if self.layout == "Spotlight" and self.motion():
                    attrs = ' rise="2800"'
            dim = "#d4d6e1" if self.config.get("contrast") else "#a9abc1"
            if self.layout == "Typewriter" and self.motion():
                future = " " * len(token[n:]) if token.isascii() else ""
            spans.append(
                f'<span foreground="{high}"{attrs}>{sung}</span><span foreground="{dim}">{future}</span>'
            )
        markup = "".join(spans)
        if self.rows[1].get_label() != markup:
            self.rows[1].set_markup(markup)

    def inhibit_idle(self, playing):
        active = (
            playing
            and not self.demo
            and self.config.get("awake")
            and self.get_visible()
        )
        if active and not self.awake_cookie:
            self.awake_cookie = self.get_application().inhibit(
                self, Gtk.ApplicationInhibitFlags.IDLE, "Displaying synchronized lyrics"
            )
        if not active and self.awake_cookie:
            self.get_application().uninhibit(self.awake_cookie)
            self.awake_cookie = 0

    def open_mini(self, *_):
        self.mode_button.popdown()
        if self.mini:
            self.mini.present()
            return
        self.mini = Gtk.ApplicationWindow(
            application=self.get_application(),
            title="Halo · Mini",
            default_width=410,
            resizable=True,
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for edge in ("start", "end", "top", "bottom"):
            getattr(box, "set_margin_" + edge)(18)
        self.mini.set_child(box)
        self.mini_song = Gtk.Label(
            css_classes=["badge"], ellipsize=Pango.EllipsizeMode.END, max_width_chars=40
        )
        self.mini_line = Gtk.Label(
            wrap=True,
            max_width_chars=32,
            justify=Gtk.Justification.CENTER,
            css_classes=["title"],
            vexpand=True,
        )
        box.append(self.mini_song)
        box.append(self.mini_line)
        row = Gtk.Box(halign=Gtk.Align.CENTER, spacing=8)
        box.append(row)
        self.mini_play = button(
            "media-playback-start-symbolic",
            "Play or pause",
            lambda *_: self.command("PlayPause"),
        )
        self.mini_play.add_css_class("primary")
        row.append(
            button(
                "media-skip-backward-symbolic",
                "Previous",
                lambda *_: self.command("Previous"),
            )
        )
        row.append(self.mini_play)
        row.append(
            button(
                "media-skip-forward-symbolic", "Next", lambda *_: self.command("Next")
            )
        )
        row.append(
            button(
                "view-fullscreen-symbolic",
                "Return to Halo",
                lambda *_: self.mini.close(),
            )
        )
        self.mini.connect("close-request", self.restore)
        self.update_mini()
        self.mini.present()
        self.set_visible(False)

    def restore(self, *_):
        self.mini = None
        self.present()
        return False

    def update_mini(self):
        if not self.mini:
            return
        self.mini_song.set_text(self.song.get_text())
        line = self.rows[1]
        if self.config.get("hide") and not self.demo:
            self.mini_line.set_text(self.artist.get_text())
        elif line.get_use_markup():
            self.mini_line.set_markup(line.get_label())
        else:
            self.mini_line.set_text(line.get_text())
        self.mini_play.set_icon_name(self.play.get_icon_name())

    def desktop_line(self, text=""):
        """Unicast plain text only while the user has explicitly enabled captions."""
        text = "" if self.config.get("hide") else " ".join(text.split())[:250]
        now = GLib.get_monotonic_time()
        panel = text if self.config.get("panel_line") else ""
        if panel != getattr(self, "_panel_text", "") or (
            panel and now >= self._panel_repeat
        ):
            self._panel_text = panel
            self._panel_repeat = now + 1000000
            if "org.gnome.Shell" in self.rim_targets:
                self.proxy.get_connection().emit_signal(
                    "org.gnome.Shell",
                    "/org/example/Halo1/Window",
                    "org.example.Halo1.Window",
                    "PanelLine",
                    GLib.Variant("(s)", (panel,)),
                )
        if not self.config.get("captions"):
            text = ""
        event = (text, int(self.config.get("display", 0)))
        if not text and not getattr(self, "_caption", ("",))[0]:
            return
        if getattr(self, "_caption", None) == event and now < self._repeat_at:
            return
        self._caption = event
        self._repeat_at = now + 1000000
        targets = (
            [self._caption_target]
            if hasattr(self, "_caption_target")
            else self.rim_targets
        )
        for destination in targets:
            self.proxy.get_connection().emit_signal(
                destination,
                "/org/example/Halo1/Window",
                "org.example.Halo1.Window",
                "Caption",
                GLib.Variant("(si)", event),
            )
