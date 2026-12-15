"""Halo's listening view. All demo timing is local and synthetic."""

import sys
import motion
import kinetic
import math
import time
import gi

gi.require_foreign("cairo")
import cairo
from gi.repository import Gtk, Gdk, GLib, Gio, Pango
from desktop import save

RECORDS = {
    "Album": ("#94f4cf", "#204754", "#322451"),
    "Ember": ("#ffbf83", "#672638", "#3f222e"),
    "Iris": ("#e4baff", "#542983", "#212959"),
    "Lagoon": ("#7aeaff", "#114b69", "#12372e"),
    "Paper": ("#eeeeee", "#323239", "#282832"),
}
SCENES = {**motion.THEMES, **RECORDS}
DEMO = [
    "Neon on the water",
    "A train across the bay",
    "The city folds its windows",
    "And gives the stars away",
    "I hear a little thunder",
    "Beneath the railway line",
    "We ride the last light home",
    "Your shadow next to mine",
]


def rgb(value):
    return tuple(int(value[i : i + 2], 16) / 255 for i in (1, 3, 5))


def clock(seconds):
    n = max(0, int(seconds))
    return f"{n // 60}:{n % 60:02}"


def button(icon, title, callback):
    widget = Gtk.Button(icon_name=icon, tooltip_text=title)
    widget.connect("clicked", callback)
    return widget


class Stage:
    def setup_stage(self, box, label):
        self.index = None
        self.karaoke = False
        self.demo = False
        self.position = 0
        self.bands = [0.0] * 10
        self.phase = 0
        self.cover = None
        self.color = "#94f4cf"
        self.scene = self.config.get("scene", "Nautilus")
        if self.scene not in SCENES:
            self.scene = "Album"
        self.build_gallery()
        self.header.insert_child_after(self.scene_menu, self.header.get_first_child())
        self.preview = Gtk.Button(label="Try demo")
        self.preview.connect("clicked", self.toggle_demo)
        self.header.insert_child_after(self.preview, self.header.get_first_child())
        if sys.platform == "darwin":
            from mac_audio import MacAudio
            self.mac = MacAudio(self)
        self.art = Gtk.DrawingArea(content_height=156, hexpand=True)
        self.art.set_draw_func(self.draw_stage)
        box.append(self.art)
        click = Gtk.GestureClick()
        click.connect(
            "released", lambda _, n, x, y: self.toggle_cinema() if n == 2 else None
        )
        self.art.add_controller(click)
        self.art_clock = self.art.add_tick_callback(self.animate)
        Gtk.Settings.get_default().connect(
            "notify::gtk-enable-animations", lambda *_: self.art.queue_draw()
        )
        self.song = label("title")
        self.artist = label("artist")
        for item in (self.song, self.artist):
            item.set_ellipsize(Pango.EllipsizeMode.END)
            item.set_wrap(False)
        self.badge = label("badge")
        self.rows = [label(style) for style in ("side", "current", "side")]
        for i, row in enumerate(self.rows):
            row.set_vexpand(True)
            row.set_cursor_from_name("pointer")

            gesture = Gtk.GestureClick()
            gesture.connect("released", lambda *_, delta=i - 1: self.jump_line(delta))
            row.add_controller(gesture)
        self.note = label("note")
        self.note.set_visible(False)
        self.note_timer = 0
        self.bar = Gtk.ProgressBar()
        box.append(self.bar)
        gesture = Gtk.GestureClick()
        gesture.connect(
            "released",
            lambda _, n, x, y: self.seek(
                self.duration * x / max(1, self.bar.get_width()) / 1000
            ),
        )
        self.bar.add_controller(gesture)
        self.footer = Gtk.Box(spacing=6)
        box.append(self.footer)
        self.status = Gtk.Label(xalign=0, hexpand=True)
        self.status.add_css_class("time")
        self.footer.append(self.status)
        self.previous = button(
            "media-skip-backward-symbolic",
            "Previous track",
            lambda *_: self.command("Previous"),
        )
        self.play = button(
            "media-playback-start-symbolic",
            "Play or pause",
            lambda *_: self.command("PlayPause"),
        )
        self.play.add_css_class("primary")
        self.next = button(
            "media-skip-forward-symbolic", "Next track", lambda *_: self.command("Next")
        )
        self.find = button("edit-find-symbolic", "Find a lyric · Ctrl+F", self.search)
        self.button = button(
            "document-open-symbolic", "Import synced lyrics (.lrc, .ttml)", self.choose
        )
        self.footer.append(self.previous)
        self.footer.append(self.play)
        self.footer.append(self.next)
        right = Gtk.Box(hexpand=True, halign=Gtk.Align.END, spacing=6)
        self.loop = Gtk.Button(
            label="A–B", tooltip_text="Mark loop start, then end. Click again to clear."
        )
        self.loop.connect("clicked", self.mark_loop)
        self.clear_loop()
        right.append(self.loop)
        right.append(self.find)
        right.append(self.button)
        self.footer.append(right)
        self.transcript = None
        self.init_layouts()
        self.render_theme()

    def build_gallery(self):
        self.scene_menu = Gtk.MenuButton(label=self.scene)
        pop = Gtk.Popover()
        self.scene_menu.set_popover(pop)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        pop.set_child(content)
        content.append(
            Gtk.Label(label="MOTION SCENES", xalign=0, css_classes=["brand"])
        )
        tiles = Gtk.Grid(column_spacing=8, row_spacing=8)
        content.append(tiles)
        self.cards = {}
        for i, name in enumerate(motion.THEMES):
            card = Gtk.Button(css_classes=["tile"])
            self.cards[name] = card
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            sample = Gtk.DrawingArea(content_width=138, content_height=66)
            sample.set_draw_func(self.draw_sample, name)
            body.append(sample)
            body.append(Gtk.Label(label=name))
            card.set_child(body)
            card.connect("clicked", lambda _, n=name: self.select_scene(n))
            tiles.attach(card, i % 3, i // 3, 1, 1)
        content.append(
            Gtk.Label(label="RECORD STYLES", xalign=0, css_classes=["brand"])
        )
        row = Gtk.Box(spacing=5)
        content.append(row)
        for name, (accent, _, _) in RECORDS.items():
            swatch = Gtk.Label()
            swatch.set_markup(f'<span foreground="{accent}">●</span>  {name}')
            pick = Gtk.Button(child=swatch, css_classes=["swatch"])
            pick.connect("clicked", lambda _, n=name: self.select_scene(n))
            row.append(pick)
        controls = Gtk.Box(spacing=12)
        controls.append(Gtk.Label(label="Motion speed", hexpand=True, xalign=0))
        self.speeds = [0.5, 1.0, 1.5, 2.0]
        self.speed = self.config.get("motion_speed", 1.0)
        if self.speed not in self.speeds:
            self.speed = 1.0
        speed = Gtk.DropDown.new_from_strings(["0.5×", "1×", "1.5×", "2×"])
        speed.set_selected(self.speeds.index(self.speed))
        speed.connect("notify::selected", self.set_speed)
        controls.append(speed)
        content.append(controls)
        self.cinema = button(
            "video-display-symbolic", "Expand art · V", self.toggle_cinema
        )
        self.header.insert_child_after(self.cinema, self.header.get_first_child())
        self.expanded = False
        self.visual_time = 2.0
        self.envelope = [0.0] * 10
        self.last_frame = None
        self.fade_start = None
        self.previous_frame = None
        self.last_canvas = None
        self.art_clock = 0

    def draw_sample(self, area, cr, w, h, name):
        motion.draw(cr, w, h, name, 2.4, motion.demo_bands(2.4))

    def set_speed(self, widget, _):
        self.speed = self.speeds[widget.get_selected()]
        self.config["motion_speed"] = self.speed
        save(self.config)

    def toggle_karaoke(self, *_):
        self.mode_button.popdown()
        self.karaoke = not self.karaoke
        if self.expanded != self.karaoke:
            self.toggle_cinema()
        self.art.queue_draw()

    def toggle_cinema(self, *_):
        self.expanded = not self.expanded
        if not self.expanded:
            self.karaoke = False
        for label in (self.song, self.artist, self.badge):
            label.set_visible(not self.expanded)
        self.render_theme()

    def layout_stage(self):
        animated = self.scene in motion.THEMES
        self.art.set_vexpand(self.expanded)
        self.art.set_content_height(
            240
            if self.expanded
            else (320 if self.is_fullscreen() else 206)
            if animated
            else 156
        )
        self.art.set_tooltip_text(
            "Double-click to restore lyrics"
            if self.expanded
            else "Double-click to expand the artwork"
        )
        for row in self.rows:
            row.set_visible(
                not self.expanded and (self.demo or not self.config.get("hide"))
            )
        for name, card in self.cards.items():
            if name == self.scene:
                card.add_css_class("selected")
            else:
                card.remove_css_class("selected")
        for widget in (self.previous, self.next, self.loop, self.button, self.find):
            widget.set_visible(not self.expanded)
        self.cinema.set_icon_name(
            "view-restore-symbolic" if self.expanded else "video-display-symbolic"
        )

    def animate(self, widget, clock):
        now = clock.get_frame_time() / 1e6
        dt = min(0.1, now - self.last_frame) if self.last_frame is not None else 0
        if dt < 0.029 and self.last_frame is not None:
            return True
        self.last_frame = now
        enabled = self.motion()
        if enabled and ((self.anchor and self.anchor[3]) or (self.mac and self.mac.live)):
            self.music_frame(dt)
            if self.kinetic.get_visible():
                self.kinetic.queue_draw()
            self.phase = self.visual_time
            for i, band in enumerate(self.bands):
                target = min(1.0, math.sqrt(max(band, 0)) * 3)
                self.envelope[i] += (target - self.envelope[i]) * (
                    1 - math.exp(-dt * (13 if target > self.envelope[i] else 4.2))
                )
            widget.queue_draw()
        elif self.fade_start is not None:
            widget.queue_draw()
        return True

    def draw_stage(self, area, cr, w, h):
        cr.save()
        self.draw_artwork(area, cr, w, h)
        cr.restore()
        if (
            self.expanded
            and self.karaoke
            and (self.demo or not self.config.get("hide"))
        ):
            kinetic.karaoke(self, cr, w, h)

    def draw_artwork(self, area, cr, w, h):
        if w < 2 or h < 2:
            return
        if self.scene not in motion.THEMES:
            self.last_canvas = None
            self.draw_record(area, cr, w, h)
            return
        # Bound software raster cost on high-DPI displays.
        scale = min(1.0, 960 / w, 500 / h)
        width, height = max(1, round(w * scale)), max(1, round(h * scale))
        canvas = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
        active = self.motion()
        motion.draw(
            cairo.Context(canvas),
            width,
            height,
            self.scene,
            self.visual_time if active else 2,
            self.envelope if active else [0.0] * 10,
            self.pulse * self.config.get("impact", 100) / 100 if active else 0,
        )
        self.last_canvas = canvas
        radius = 18
        for x, y, angle in [
            (w - radius, radius, -1),
            (w - radius, h - radius, 0),
            (radius, h - radius, 1),
            (radius, radius, 2),
        ]:
            cr.arc(x, y, radius, angle * math.pi / 2, (angle + 1) * math.pi / 2)
        cr.close_path()
        cr.clip()
        cr.scale(w / width, h / height)
        cr.set_source_surface(canvas)
        cr.paint()
        if self.fade_start is not None:
            pct = min(1, (time.monotonic() - self.fade_start) / 0.54) if active else 1
            if pct >= 1 or self.previous_frame is None:
                self.fade_start = None
                self.previous_frame = None
            else:
                cr.scale(
                    width / self.previous_frame.get_width(),
                    height / self.previous_frame.get_height(),
                )
                cr.set_source_surface(self.previous_frame)
                cr.paint_with_alpha(1 - pct * pct * (3 - 2 * pct))

    def clear_loop(self):
        if self.note_timer:
            GLib.source_remove(self.note_timer)
            self.note_timer = 0
            self.note.set_visible(False)
        self.start_point = None
        self.end_point = None
        self.pending_loop = None
        self.loop.set_label("A–B")
        self.loop.remove_css_class("primary")

    def mark_loop(self, *_):
        if self.end_point is not None:
            self.clear_loop()
            return
        if self.start_point is None:
            self.start_point = max(0, self.position)
            self.loop.set_label("Set B")
            self.message(
                "Loop starts at "
                + clock(self.start_point)
                + ". Select Set B at least 2 seconds later."
            )
        elif self.position - self.start_point < 2:
            self.clear_loop()
            self.message("Loop cleared. Pick two points at least 2 seconds apart.")
        else:
            self.end_point = self.position
            self.loop.add_css_class("primary")
            self.loop.set_label("Stop loop")
            self.message(
                "Repeating " + clock(self.start_point) + " – " + clock(self.end_point)
            )
            self.tick()

    def repeat_if_due(self, seconds):
        if self.end_point is None:
            return False
        if self.pending_loop is not None:
            if seconds < self.end_point:
                self.pending_loop = None
            elif time.monotonic() - self.pending_loop > 3:
                self.clear_loop()
                self.message("Loop stopped. The player did not report a seek.")
            return False
        if seconds >= self.end_point:
            self.pending_loop = time.monotonic()
            self.seek(self.start_point)
            return True
        return False

    def select_scene(self, name):
        self.previous_frame = self.last_canvas
        self.fade_start = (
            time.monotonic()
            if self.motion() and self.last_canvas and name in motion.THEMES
            else None
        )
        self.scene = name
        self.config["scene"] = name
        save(self.config)
        self.scene_menu.set_label(name)
        self.scene_menu.popdown()
        self.render_theme()

    def render_theme(self):
        self.layout_stage()
        accent, first, last = SCENES[self.scene]
        if self.scene == "Album" and self.pixels and not self.demo:
            c = rgb(self.accent)
            accent = "#" + "".join(f"{int(150 + 105 * v):02x}" for v in c)
            first = "#" + "".join(f"{int(16 + 66 * v):02x}" for v in c)
            last = "#" + "".join(f"{int(12 + 32 * v):02x}" for v in reversed(c))
        self.color = accent
        contrast = self.config.get("contrast")
        if contrast:
            first = last = "#101018"
        dim = "#ffffff" if contrast else "#c4c2d5"
        scale = self.library[self.pack]["lyrics"]["active_scale"]
        opacity = (
            1
            if contrast
            else 0.63 + 0.3 * self.library[self.pack]["lyrics"]["dim_opacity"]
        )
        size = round(
            (43 if self.is_fullscreen() else 31)
            * scale
            * self.config.get("text_scale", 100)
            / 100
        )
        self.theme.load_from_data(
            f"""
        window {{background:linear-gradient(148deg,{first},#111321 49%,{last});color:#fafaff;}}
        .brand {{color:{accent};font-size:15px;letter-spacing:4px;font-weight:900;}}
        .title {{font-weight:800;font-size:23px;}}
        .artist {{font-size:15px;color:#d4d5e5;}}
        .badge {{font-weight:bold;color:{accent};font-size:12px;letter-spacing:1px;}}
        .audition {{background:linear-gradient(132deg,{first},#0c1021);border-radius:14px;padding:8px 10px;}}
        button.tile {{padding:5px 5px 8px;border-radius:12px;border:2px solid transparent;}}
        button.tile.selected {{border-color:{accent};}}
        button.swatch {{padding:6px 10px;}}
        .note {{color:#ffd5ad;}}
        .current,.side {{font-family:"{self.config.get("face", "Sans")}";}}
        .current {{font-size:{size}px;font-weight:800;letter-spacing:-.6px;color:white;}}
        .side {{font-size:19px;color:{dim};opacity:{opacity};}}
        .side:hover {{opacity:1;color:{accent};}}
        .time {{font-size:13px;font-weight:600;color:#d9d8e4;}}
        popover contents {{background:#1a1d2e;color:white;padding:14px;border-radius:18px;}}
        button {{border:none;box-shadow:none;text-shadow:none;color:#fff;background:rgba(238,240,255,.09);padding:9px 14px;border-radius:24px;}}
        button:hover {{background:rgba(238,240,255,.2);}}
        button.primary {{background:{accent};color:#131627;padding:13px 21px;}}
        {self.layout_css()}
        progressbar trough {{border:none;background:rgba(234,239,255,.15);min-height:7px;border-radius:10px;}}
        progressbar progress {{border:none;min-width:2px;margin:0;background:{accent};min-height:7px;border-radius:10px;}}
        """.encode()
        )
        self.art.queue_draw()

    def motion(self):
        return not self.config.get(
            "comfort"
        ) and Gtk.Settings.get_default().get_property("gtk-enable-animations")

    def draw_record(self, area, cr, w, h):
        if self.scene == "Album" and self.expanded and self.cover and not self.demo:
            cover = self.cover
            amplitude = self.pulse if self.motion() else 0
            phase = self.phase if self.motion() else 0
            cr.save()
            cr.translate(w * 0.5, h * 0.5)
            scale = max(w / cover.get_width(), h / cover.get_height()) * (
                1.13 + 0.047 * math.sin(phase * 0.35) + 0.026 * amplitude
            )
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(
                cr,
                cover,
                -cover.get_width() * (0.5 + 0.028 * math.cos(phase * 0.32)),
                -cover.get_height() * (0.5 + 0.025 * math.sin(phase * 0.24)),
            )
            cr.paint()
            cr.restore()
            shade = cairo.RadialGradient(
                w * 0.5, h * 0.5, 0, w * 0.5, h * 0.5, max(w, h) * 0.63
            )
            shade.add_color_stop_rgba(0, 0, 0, 0, 0)
            shade.add_color_stop_rgba(1, 0, 0, 0, 0.83)
            cr.set_source(shade)
            cr.paint()
            return
        r = min(h * 0.43, w * 0.2)
        cr.translate(w / 2, h / 2)
        c = rgb(self.color)
        tau = math.tau
        glow = cairo.RadialGradient(0, 0, r * 0.78, 0, 0, r * 1.35)
        glow.add_color_stop_rgba(0, *c, 0.42)
        glow.add_color_stop_rgba(1, *c, 0)
        cr.save()
        cr.scale(1.45, 0.85)
        cr.set_source(glow)
        cr.paint()
        cr.restore()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for side in (-1, 1):
            count = max(1, int((w * 0.46 - r - 24) / 7))
            for i in range(count):
                t = i / count
                band = self.bands[min(9, int(t * 10))]
                peak = min(1, math.sqrt(max(0, band)) * 3)
                length = 1 + (1 - t) * (
                    (3 + 4 * math.sin(12 * t + self.phase) ** 2) + peak * r * 0.56
                )
                x = side * (r + 24 + i * 7)
                cr.set_source_rgba(*c, 0.15 + (1 - t) * 0.6)
                cr.set_line_width(2.6)
                cr.move_to(x, -length)
                cr.line_to(x, length)
                cr.stroke()

        def circle(rad, col):
            cr.arc(0, 0, rad, 0, tau)
            cr.set_source_rgb(*col)
            cr.fill()

        if self.motion() and self.pulse > 0.04:
            cr.arc(0, 0, r + 4 + (0.95 - self.pulse) * 10, 0, tau)
            cr.set_source_rgba(*c, 0.65 * self.pulse)
            cr.set_line_width(2)
            cr.stroke()
        circle(r + 2, c)
        circle(r, (0.055, 0.06, 0.10))
        if self.cover and not self.demo:
            cr.save()
            cr.arc(0, 0, r - 2, 0, tau)
            cr.clip()
            cr.scale(2 * r / self.cover.get_width(), 2 * r / self.cover.get_height())
            Gdk.cairo_set_source_pixbuf(
                cr,
                self.cover,
                -self.cover.get_width() / 2,
                -self.cover.get_height() / 2,
            )
            cr.paint()
            cr.restore()
        else:
            cr.save()
            cr.rotate(self.phase * 0.2)
            for i in range(13):
                cr.set_line_width(0.9)
                cr.set_source_rgba(*c, 0.12 + i * 0.014)
                cr.arc(0, 0, r * (0.38 + i * 0.046), 0, tau)
                cr.stroke()
            for i in (0, math.pi):
                for j in range(32):
                    cr.set_source_rgba(*c, 0.14 * math.sin(j * 0.098))
                    cr.move_to(0, 0)
                    cr.arc(0, 0, r - 1, i + j * 0.024, i + (j + 1) * 0.024)
                    cr.fill()
            cr.restore()
            circle(r * 0.36, c)
            circle(r * 0.08, (0.09, 0.11, 0.18))

    def message(self, text):
        if self.note_timer:
            GLib.source_remove(self.note_timer)
        self.note.set_text(text)
        self.note.set_visible(True)

        def clear():
            self.note.set_visible(False)
            self.note_timer = 0
            return False

        self.note_timer = GLib.timeout_add(3200, clear)

    def update_buttons(self):
        self.clear_loop()
        self.loop.set_sensitive(bool(self.key and (self.duration or self.lines)))
        self.find.set_sensitive(bool(self.lines))
        self.play.set_sensitive(bool(self.key))
        for b in (self.previous, self.next):
            b.set_sensitive(bool(self.key))
        self.bar.set_cursor_from_name("pointer" if self.duration else "default")
        self.bar.set_sensitive(bool(self.duration))
        self.bands = [0.0] * 10
        if not self.key:
            self.play.set_icon_name("media-playback-start-symbolic")
            self.envelope = [0.0] * 10
        self.art.queue_draw()
        if self.transcript:
            self.transcript.close()

    def toggle_demo(self, *_):
        self.reset_rhythm()
        self.sound.popdown()
        self.demo = not self.demo
        if self.demo and self.proxy.get_name_owner():
            self.prop("GlowEnabled", "b", False)
        self.illuminate(0)
        self.preview.set_label("Exit demo" if self.demo else "Try demo")
        self.menu.set_sensitive(not self.demo)
        self.anchor = None
        self.position = 0
        self.visual_time = 2.0
        self.phase = 0
        if not self.demo:
            if self.mac:
                self.mac.demo()
            self.key = None
            self.refresh()
            return
        self.key = "demo"
        self.song.set_text("Last Light")
        self.artist.set_text("Halo Sessions · Instrumental" if self.mac else "Halo Sessions · Silent preview")
        self.badge.set_text("WORD SYNC   /   DEMO")
        self.button.set_sensitive(False)
        self.lines = []
        for i, s in enumerate(DEMO):
            parts = s.split()
            words = [
                dict(
                    text=t + (" " if j < len(parts) - 1 else ""),
                    start_ms=4000 * i + 3200 * j / len(parts),
                    end_ms=4000 * i + 3200 * (j + 1) / len(parts),
                )
                for j, t in enumerate(parts)
            ]
            self.lines.append(dict(text=s, start_ms=4000 * i, words=words))
        self.times = [line["start_ms"] for line in self.lines]
        self.duration = len(DEMO) * 4000
        self.index = None
        for row in self.rows:
            row.set_visible(True)
        self.anchor = (0, time.monotonic(), 1, True)
        if self.mac:
            self.mac.demo()
        self.update_buttons()
        self.render_theme()
        self.tick()

    def jump_line(self, delta):
        if self.index is None:
            return
        i = self.index + delta
        if 0 <= i < len(self.lines):
            self.seek(self.times[i] / 1000)

    def seek(self, seconds):
        if not self.key or not self.duration and not self.lines:
            return
        if not self.duration and not self.anchor:
            return
        seconds = max(
            0, min(seconds, self.duration / 1000) if self.duration else seconds
        )
        if self.demo:
            self.anchor = (seconds, time.monotonic(), 1, self.anchor[3])
            if self.mac:
                self.mac.demo()
            self.tick()
        else:
            self.command(
                "Seek", GLib.Variant("(x)", (round((seconds - self.position) * 1e6),))
            )

    def command(self, action, args=None):
        if self.demo:
            if action == "PlayPause":
                self.anchor = (self.position, time.monotonic(), 1, not self.anchor[3])
                if self.mac:
                    self.mac.demo()
            else:
                self.seek(
                    (self.position + (4 if action == "Next" else -4))
                    % (self.duration / 1000)
                )
            self.tick()
            return
        if not self.player.startswith("org.mpris.MediaPlayer2."):
            return

        def completed(conn, result):
            try:
                conn.call_finish(result)
            except GLib.Error:
                if action == "Seek":
                    self.clear_loop()
                self.message("Your player couldn’t perform this action.")

        self.proxy.get_connection().call(
            self.player,
            "/org/mpris/MediaPlayer2",
            "org.mpris.MediaPlayer2.Player",
            action,
            args,
            None,
            Gio.DBusCallFlags.NO_AUTO_START,
            1600,
            None,
            completed,
        )

    def search(self, *_):
        if not self.lines:
            return
        if self.transcript:
            self.transcript.present()
            return
        view = Gtk.Window(
            title="Find a lyric",
            transient_for=self,
            modal=True,
            default_width=500,
            default_height=490,
        )
        self.transcript = view
        view.connect("close-request", lambda *_: setattr(self, "transcript", None))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for edge in ("start", "end", "top", "bottom"):
            getattr(box, "set_margin_" + edge)(16)
        view.set_child(box)
        query = Gtk.SearchEntry(placeholder_text="Search this track")
        box.append(query)
        align = Gtk.ToggleButton(label="Sync lyrics to what I hear")
        track = self.key
        hint = Gtk.Label(wrap=True, xalign=0)

        def mode(*_):
            hint.set_text(
                "Click the line as it starts. The music keeps playing. Timing offsets still apply."
                if align.get_active()
                else "Click a line to seek to it."
            )

        def follow(*_):
            try:
                self.call("FollowPlayer", GLib.Variant("(s)", (track,)))
            except GLib.Error as error:
                hint.set_text(error.message)
                return
            view.close()
            self.message("Following player timing")

        if not self.demo:
            controls = Gtk.Box(spacing=8)
            controls.append(align)
            reset = Gtk.Button(label="Follow player")
            reset.connect("clicked", follow)
            controls.append(reset)
            box.append(controls)
            align.connect("toggled", mode)
            mode()
            box.append(hint)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        box.append(scroll)

        def go(_, i):
            if align.get_active():
                try:
                    self.call(
                        "AlignLyrics", GLib.Variant("(st)", (track, self.times[i]))
                    )
                except GLib.Error as error:
                    hint.set_text(error.message)
                    return
                view.close()
                self.message("Lyrics aligned · Ctrl+F to reset")
            else:
                view.close()
                self.seek(self.times[i] / 1000)

        def fill(*_):
            results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            scroll.set_child(results)
            term = query.get_text().casefold()
            count = 0
            for i, line in enumerate(self.lines):
                if term in line["text"].casefold():
                    text = Gtk.Label(
                        label=clock(self.times[i] / 1000) + "     " + line["text"],
                        xalign=0,
                        ellipsize=Pango.EllipsizeMode.END,
                    )
                    b = Gtk.Button(child=text)
                    if i == self.index:
                        b.add_css_class("primary")
                    b.connect("clicked", go, i)
                    results.append(b)
                    count += 1
                    if count == 300:
                        break
            if not count:
                results.append(Gtk.Label(label="No matching lyrics"))

        query.connect("search-changed", fill)
        query.connect("stop-search", lambda *_: view.close())
        fill()
        view.present()
        query.grab_focus()
