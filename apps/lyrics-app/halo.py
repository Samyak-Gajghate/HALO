"""GTK lyrics window for Halo's session service."""

import bisect
import hashlib
import os
import shutil
import time
import threading
import math
import json
import subprocess
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Gdk, GdkPixbuf
from desktop import preferences, save, packs, install, thumbnail, PACKS

BUS = "org.example.Halo1.Core"
ROOT = Path(__file__).resolve().parents[2]


from stage import Stage, clock


from light import Lights


from typography import LyricsView


from integrations import PlayerTools, spotify_status


class Window(Stage, Lights, LyricsView, PlayerTools, Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(
            application=app, title="Halo", default_width=610, default_height=480
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for edge in ("start", "end", "top", "bottom"):
            getattr(box, "set_margin_" + edge)(28)
        self.edge = Gtk.Box()
        self.edge.append(box)
        box.set_hexpand(True)
        self.edge.add_css_class("edge")
        self.mac = None
        self.init_lights()

        def label(style):
            widget = Gtk.Label(
                wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=48
            )
            widget.add_css_class(style)
            box.append(widget)
            return widget

        self.presenter = False
        self.key = None
        self.controls(box)
        self.setup_stage(box, label)
        self.make_player_tools()
        self.install_panel_actions()
        self.monitor_spotify()
        self.connect("notify::fullscreened", lambda *_: self.render_theme())
        self.proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            None,
            BUS,
            "/org/example/Halo1/Core",
            BUS,
            None,
        )
        self.proxy.connect("notify::g-name-owner", self.refresh)
        self.proxy.connect("g-signal", self.signal)
        self.child = None
        if not self.proxy.get_name_owner():
            self.child = subprocess.Popen([ROOT / "target/debug/halod"])
        self.refresh()
        self.timer = GLib.timeout_add(60, self.tick)

    def controls(self, box):
        self.accent = "#91ebdb"
        self.config = preferences()
        self.offline = "HALO_OFFLINE" in os.environ
        self.set_default_size(
            max(660, self.config.get("width", 820)),
            max(655, self.config.get("height", 740)),
        )
        self.anchor = None
        self.art_url = None
        self.pixels = b""
        self.theme = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(self.get_display(), self.theme, 610)
        self.library = packs()
        self.pack = self.config.get("pack", "aurora")
        if self.pack not in self.library:
            self.pack = "aurora"
        header = Gtk.Box(spacing=8)
        box.append(header)
        brand = Gtk.Label(label="◯   HALO", hexpand=True, xalign=0)
        brand.add_css_class("brand")
        header.append(brand)
        self.menu = Gtk.MenuButton(label="Settings")
        header.append(self.menu)
        expand = Gtk.Button(
            icon_name="view-fullscreen-symbolic", tooltip_text="Full screen · F11"
        )
        expand.connect("clicked", lambda *_: self.toggle())
        header.append(expand)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.keypress)
        self.add_controller(keys)
        self.header = header

        self.panel = Gtk.Popover()
        self.menu.set_popover(self.panel)
        self.panel.connect("show", lambda *_: self.settings())
        self.settings()

    def toggle(self):
        self.unfullscreen() if self.is_fullscreen() else self.fullscreen()

    def keypress(self, _, key, *args):
        if (
            key in (Gdk.KEY_Left, Gdk.KEY_Right)
            and args[-1] & Gdk.ModifierType.CONTROL_MASK
            and self.key
        ):
            self.jump(-15 if key == Gdk.KEY_Left else 15)
            return True
        if key == Gdk.KEY_m and args[-1] & Gdk.ModifierType.CONTROL_MASK:
            self.open_mini()
            return True
        if key == Gdk.KEY_l and not args[-1] & Gdk.ModifierType.CONTROL_MASK:
            self.mode_button.popup()
            return True
        if key == Gdk.KEY_space and not self.panel.get_visible() and self.key:
            self.command("PlayPause")
            return True
        if key == Gdk.KEY_t and args[-1] & Gdk.ModifierType.CONTROL_MASK:
            self.time_lyrics()
            return True
        if key == Gdk.KEY_f and args[-1] & Gdk.ModifierType.CONTROL_MASK:
            self.search()
            return True
        if key == Gdk.KEY_k and not args[-1] & (
            Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
        ):
            self.toggle_karaoke()
            return True
        if key == Gdk.KEY_v and not args[-1] & (
            Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
        ):
            self.toggle_cinema()
            return True
        if key == Gdk.KEY_Escape and self.expanded:
            self.toggle_cinema()
            return True
        if key == Gdk.KEY_F11:
            self.toggle()
            return True
        if key == Gdk.KEY_Escape:
            self.unfullscreen()
            return True
        return False

    def prop(self, name, sig, value):
        self.call(
            "org.freedesktop.DBus.Properties.Set",
            GLib.Variant("(ssv)", (BUS, name, GLib.Variant(sig, value))),
        )

    def settings(self):
        sc = Gtk.ScrolledWindow(min_content_width=350, min_content_height=400)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.panel.set_child(sc)
        sc.set_child(content)

        def row(text, widget=None):
            box = Gtk.Box(spacing=8)
            box.append(
                Gtk.Label(
                    label=text, hexpand=True, xalign=0, wrap=True, max_width_chars=38
                )
            )
            if widget:
                box.append(widget)
            content.append(box)

        row("Compatibility")
        self.check = Gtk.Label(wrap=True, xalign=0, max_width_chars=40)
        content.append(self.check)
        if hasattr(self, "proxy"):
            self.diagnose()
        for name, title in [
            ("online", "LRCLIB & remote covers"),
            ("amll", "AMLL word sync · Spotify"),
            ("translation", "Show embedded translation"),
            ("romanization", "Show embedded pronunciation"),
            ("glow", "Enable edge lighting"),
            ("comfort", "Reduce motion"),
            ("contrast", "High contrast"),
            ("hide", "Hide lyrics"),
            ("captions", "Desktop lyrics · requires presenter"),
            ("panel_line", "Lyrics in top bar · GNOME"),
            ("awake", "Keep awake while playing"),
        ]:
            btn = Gtk.Switch(
                active=bool(self.config.get(name, False))
                and not (name in ("online", "amll") and self.offline)
            )
            btn.set_sensitive(not (name in ("online", "amll") and self.offline))
            btn.connect(
                "notify::active", lambda b, _, k=name: self.change(k, b.get_active())
            )
            row(title, btn)
        if hasattr(self, "proxy"):
            self.player_settings(row)
        self.configure_type(row)
        self.configure_lights(row)
        row(
            "Online sends title and artist to LRCLIB and loads supported covers. AMLL sends the Spotify track ID to GitHub for timed lyrics. Only Music mode analyses system output in memory. No microphone or recordings."
        )
        for key, title in [
            ("global", "Global timing (ms)"),
            (self.track_pref(), "Track timing (ms)"),
        ]:
            spin = Gtk.SpinButton.new_with_range(-10000, 10000, 50)
            spin.set_value(self.config.get(key, 0))
            spin.set_sensitive(key != "track:")
            spin.connect(
                "value-changed", lambda b, k=key: self.change(k, b.get_value_as_int())
            )
            row(title, spin)
        editor = Gtk.Button(label="Time lyrics by tapping…")
        editor.set_sensitive(bool(getattr(self, "key", None)) and not self.demo)
        editor.connect("clicked", self.time_lyrics)
        content.append(editor)
        if getattr(self, "lines", []):
            forget = Gtk.Button(label="Forget lyrics for this track")
            forget.connect("clicked", self.forget, self.key)
            content.append(forget)
        row("Positive values advance lyrics. F11 toggles full screen.")
        ids = list(self.library)
        select = Gtk.DropDown.new_from_strings([self.library[x]["name"] for x in ids])
        select.set_selected(ids.index(self.pack))
        select.connect(
            "notify::selected", lambda b, _: self.change("pack", ids[b.get_selected()])
        )
        row("Style pack", select)
        row(spotify_status())
        manage = Gtk.Button(label="Manage Spicetify…")
        manage.connect("clicked", self.open_manager)
        content.append(manage)
        export = Gtk.Button(label="Export Spicetify theme ZIP")
        export.connect("clicked", self.export_themes)
        content.append(export)
        builtins = Gtk.Box(spacing=5, orientation=Gtk.Orientation.VERTICAL)
        for file in sorted((ROOT / "site").glob("*.halopack")):
            if file.stem in self.library:
                continue
            btn = Gtk.Button(label="Add " + file.stem.title())
            btn.connect("clicked", lambda _, p=file: self.add_builtin(p))
            builtins.append(btn)
        if builtins.get_first_child():
            gallery = Gtk.Expander(label="Browse bundled packs")
            gallery.set_child(builtins)
            content.append(gallery)
        for label, cb in [
            ("Install .halopack", self.pick_pack),
            ("Remove selected pack", self.remove_pack),
        ]:
            b = Gtk.Button(label=label)
            b.connect("clicked", cb)
            if label.startswith("Remove"):
                b.set_sensitive(not (ROOT / "packs" / self.pack).exists())
            content.append(b)
        item = self.library[self.pack]
        row(f"{item['name']} · {item['author']} · {item['license']}")
        row(
            "Built with GTK, PyGObject, Rust, zbus and SQLite. Enhanced LRC and TTML support word timing."
        )

    def open_manager(self, *_):
        from spice_view import Manager
        from configparser import Error

        self.panel.popdown()
        try:
            self.manager = Manager(self)
            self.manager.present()
        except (OSError, ValueError, Error) as exc:
            self.message(str(exc))

    def diagnose(self):
        session = os.getenv("XDG_SESSION_TYPE", "unknown")
        status = (
            "Play a track in an MPRIS player."
            if not self.key
            else self.player.removeprefix("org.mpris.MediaPlayer2.")
        )
        if not self.proxy.get_name_owner():
            status = "Daemon unavailable. Restart Halo."
        if self.key and self.panel.get_visible() and self.proxy.get_name_owner():
            try:
                if self.call("Doctor")[0].get("timing") == "Estimated":
                    status += " · Estimated timing. Use Ctrl+F to align lyrics."
            except GLib.Error:
                pass
        glow = "Glow off"
        if self.config.get("glow"):
            glow = (
                "Install and enable the Halo GNOME extension for desktop edges."
                if not self.presenter
                else "Desktop presenter connected"
            )
            if self.audio_active() and not shutil.which("parec"):
                glow = "Install pulseaudio-utils for glow."
        self.check.set_text(
            f"{session.upper()} · {status}\n{self.badge.get_text()}\n{glow}"
        )

    def track_pref(self):
        return "track:" + (
            hashlib.sha256(self.key.encode()).hexdigest()
            if getattr(self, "key", None)
            else ""
        )

    def change(self, k, v):
        self.config[k] = v
        if k in ("light_mode", "glow"):
            self.reset_rhythm()
            self.illuminate(0)
        self.update_readout()
        if k in ("comfort", "glow"):
            self.envelope = [0.0] * 10
            self.bands = [0.0] * 10
            self.art.queue_draw()
        if k in ("glow", "comfort"):
            self.bar.set_opacity(1)
        save(self.config)
        if k == "pack":
            self.pack = v
        self.sync()
        if k in ("online", "hide"):
            self.art_url = None
            self.refresh()
        if k == "pack":
            GLib.idle_add(self.settings)
        self.diagnose()

    def sync(self):
        if not self.proxy.get_name_owner():
            return
        self.prop("ExcludedPlayers", "as", self.config.get("excluded", []))
        self.prop("Amll", "b", bool(self.config.get("amll")) and not self.offline)
        self.prop("Online", "b", bool(self.config.get("online")) and not self.offline)
        self.prop("ActivePack", "s", self.pack)
        self.prop("GlowEnabled", "b", self.audio_active() and not self.demo)
        self.prop(
            "LyricsOffsetMs",
            "i",
            self.config.get("global", 0) + self.config.get(self.track_pref(), 0),
        )
        self.style()

    def style(self):
        opts = self.light_options()
        color = json.loads(
            self.call("Style", GLib.Variant("(ays)", (self.pixels, json.dumps(opts))))[
                0
            ]
        )
        self.edge_palette = [color["glow_core"], color["glow_halo"]]
        self.ensure_rims()
        self.accent = color["accent"]
        self.soft = color["accent_soft"]
        self.light_canvas.queue_draw()
        if not self.config.get("glow"):
            self.illuminate(0)
        self.render_theme()

    def load_art(self, url, online):
        try:
            pix = thumbnail(url, online)
        except Exception:
            return
        if pix:
            GLib.idle_add(self.show_art, url, pix)

    def show_art(self, url, pix):
        if self.art_url != url or not self.proxy.get_name_owner():
            return
        self.cover = pix

        small = pix.scale_simple(32, 32, GdkPixbuf.InterpType.BILINEAR)
        raw = small.get_pixels()
        self.pixels = b"".join(
            raw[i : i + 3] for i in range(0, len(raw), small.get_n_channels())
        )
        self.style()

    def add_builtin(self, path):
        try:
            name = install(path)
            self.library = packs()
            self.change("pack", name)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            self.check.set_text(str(error))

    def pick_pack(self, *_):
        self.dialog = Gtk.FileChooserNative.new(
            "Select a .halopack", self, Gtk.FileChooserAction.OPEN, "Install", "Cancel"
        )
        self.dialog.connect("response", self.add_pack)
        self.dialog.show()

    def add_pack(self, dialog, response):
        if response != Gtk.ResponseType.ACCEPT:
            return
        try:
            name = install(Path(dialog.get_file().get_path()))
            self.library = packs()
            self.change("pack", name)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            subprocess.SubprocessError,
        ) as e:
            self.check.set_text(f"Could not install pack. {e}")

    def remove_pack(self, *_):
        if (ROOT / "packs" / self.pack).exists():
            return
        Gio.File.new_for_path(str(PACKS / self.pack)).trash(None)
        self.library = packs()
        self.change("pack", "aurora")

    def tick(self):
        if self.mac:
            self.mac.poll()
        self.ambient()
        self.audition.update()
        self.inhibit_idle(bool(self.key and self.anchor and self.anchor[3]))
        self.update_mini()
        self.show_annotation()
        if self.karaoke:
            self.art.queue_draw()
        if self.kinetic.get_visible():
            self.kinetic.queue_draw()
        if self.panel.get_visible():
            self.update_readout()
        if not self.anchor or not self.key:
            self.desktop_line()
            return True
        seconds, base, rate, playing = self.anchor
        if playing:
            elapsed = time.monotonic() - base
            seconds += rate * (elapsed if self.demo else min(1, elapsed))
        self.position = seconds
        if self.repeat_if_due(seconds):
            return True
        if self.demo:
            seconds %= self.duration / 1000
            self.bands = (
                [
                    (0.15 + 0.85 * abs(math.sin(3 * seconds + i * 0.64))) ** 4 * 0.12
                    for i in range(10)
                ]
                if self.motion()
                else [0.0] * 10
            )
        self.position = seconds

        self.play.set_icon_name(
            "media-playback-pause-symbolic"
            if playing
            else "media-playback-start-symbolic"
        )
        suffix = "  /  " + clock(self.duration / 1000) if self.duration else ""
        self.status.set_text(
            ("Playing" if playing else "Paused") + "   " + clock(seconds) + suffix
        )
        if self.duration:
            self.bar.set_fraction(max(0, min(1, seconds * 1000 / self.duration)))
        index = bisect.bisect_right(self.times, seconds * 1000) - 1
        if self.lines and index != self.index:
            self.index = index
            self.place_lines()
            for i, row in enumerate(self.rows, index - 1):
                row.set_text(self.lines[i]["text"] if 0 <= i < len(self.lines) else "")
        if index >= 0 and (words := self.lines[index]["words"]):
            self.highlight(words, seconds)
        self.desktop_line(
            self.lines[index]["text"]
            if playing and 0 <= index < len(self.lines)
            else ""
        )
        return True

    def call(self, name, args=None):
        return self.proxy.call_sync(
            name, args, Gio.DBusCallFlags.NONE, 2000, None
        ).unpack()

    def refresh(self, *_):
        if self.demo or (self.mac and self.mac.meter):
            return
        connected = self.proxy.get_name_owner()
        data = self.call("GetNowPlaying")[0] if connected else {}
        track = json.loads(data.get("json", "{}"))
        old = self.key
        self.key = data.get("key")
        if not self.key or not connected:
            self.illuminate(0)
        self.player = track.get("player", "")
        if old != self.key:
            self.sound.popdown()
        if self.panel.get_visible() and old != self.key:
            GLib.idle_add(self.settings)
        if self.key != old:
            self.reset_rhythm()
            self.anchor = None
            self.position = 0
        url = track.get("art_url")
        if url != self.art_url:
            self.art_url = url
            self.cover = None
            self.pixels = b""
            if url:
                threading.Thread(
                    target=self.load_art,
                    args=(url, self.config.get("online") and not self.offline),
                    daemon=True,
                ).start()
        if connected:
            self.sync()
        self.button.set_sensitive(bool(self.key and track.get("title")))
        self.song.set_text(
            track.get("title") or ("Untitled" if track else "Waiting for music")
        )
        self.artist.set_text(
            " · ".join(
                track.get("artists", [])
                + ([track["album"]] if track.get("album") else [])
            )
        )
        self.duration = track.get("duration_ms") or 0
        self.bar.set_fraction(0)
        self.bar.set_opacity(1)
        self.status.set_text("Ready" if connected else "Connecting…")
        doc = (
            self.call("GetLyrics", GLib.Variant("(s)", (self.key,)))[0]
            if self.key
            else ""
        )
        parsed = json.loads(doc) if doc else {}
        self.lines = parsed.get("lines", [])
        self.voices = {line.get("voice") for line in self.lines if line.get("voice")}
        mode = "Word sync" if parsed.get("granularity") == "word" else "Line sync"
        self.badge.set_text(
            mode + " · " + parsed["source"]
            if doc
            else (
                " + ".join(
                    [
                        name
                        for k, name in (("online", "LRCLIB"), ("amll", "AMLL"))
                        if self.config.get(k) and not self.offline
                    ]
                    + ["Local"]
                )
            )
        )
        self.diagnose()
        if self.config.get("hide"):
            self.lines = []
        for row in self.rows:
            row.set_visible(not self.config.get("hide"))
        self.times = [line["start_ms"] for line in self.lines]
        self.index = None
        for row in self.rows:
            row.set_text("")
        self.rows[1].set_text(
            ""
            if doc
            else (
                "Import LRC or TTML, or choose a source in Settings"
                if track
                else "Play a song in your music app"
            )
        )

        self.update_buttons()
        self.render_theme()

    def signal(self, proxy, sender, name, args):
        if self.demo:
            return
        if name == "PresenterConnected":
            self.presenter = True
            self.diagnose()
            # On startup the presenter can register before the proxy sees
            # the service owner. The owner-change refresh also sends the palette.
            if proxy.get_name_owner():
                self.style()
        if name in ("NowPlayingChanged", "LyricsReady"):
            self.refresh()
        elif name == "ClockAnchor" and self.key:
            seconds, stamp, rate, playing = args.unpack()
            now = time.monotonic()
            base = stamp / 1e6
            # Older daemons published process-relative timestamps.
            if not 0 <= now - base < 30:
                base = now
            self.anchor = seconds, base, rate, playing
            self.tick()
        elif name == "Rhythm":
            self.rhythm(*args.unpack())
        elif name == "Spectrum" and self.audio_active():
            bands, level = args.unpack()
            if self.motion() and len(bands) == 10:
                self.bands = bands
            self.illuminate(level)
            if not self.config.get(
                "comfort"
            ) and Gtk.Settings.get_default().get_property("gtk-enable-animations"):
                self.bar.set_opacity(0.6 + level * 0.4)

    def time_lyrics(self, *_):
        from timing import Timing

        self.panel.popdown()
        if self.key and not self.demo:
            self.editor = Timing(self)
            self.editor.present()

    def forget(self, b, key):
        if key != self.key:
            return
        if b.get_label() != "Confirm removal":
            b.set_label("Confirm removal")
            return
        self.call("ForgetLyrics", GLib.Variant("(s)", (key,)))
        self.panel.popdown()

    def choose(self, *_):
        self.dialog = Gtk.FileChooserNative.new(
            "Import lyrics", self, Gtk.FileChooserAction.OPEN, "Import", "Cancel"
        )
        self.dialog.connect("response", self.import_file, self.key)
        self.dialog.show()

    def import_file(self, dialog, response, key):
        if response != Gtk.ResponseType.ACCEPT:
            return
        try:
            with open(dialog.get_file().get_path(), "rb") as stream:
                raw = stream.read(524289)
            if len(raw) > 524288 or b"\0" in raw:
                raise ValueError("Choose a UTF-8 LRC or TTML file up to 512 KiB.")
            self.call(
                "ImportLyrics", GLib.Variant("(ss)", (key, raw.decode("utf-8-sig")))
            )
        except (OSError, ValueError, TypeError, GLib.Error) as error:
            message = Gtk.MessageDialog(
                transient_for=self,
                modal=True,
                buttons=Gtk.ButtonsType.CLOSE,
                text="Could not import lyrics",
                secondary_text=str(error),
            )
            message.connect("response", lambda widget, _: widget.destroy())
            message.present()

    def install_panel_actions(self):
        # GApplication exports these on the user session bus for the shell menu.
        self.panel_action = Gio.SimpleAction.new_stateful(
            "lyric-layout",
            GLib.VariantType.new("s"),
            GLib.Variant("as", self.config.get("pinned", [])),
        )

        def select(_, arg):
            from typography import STYLES

            name = arg.get_string()
            if name in STYLES:
                self.set_layout(name)

        self.panel_action.connect("activate", select)
        self.get_application().add_action(self.panel_action)
        self.shortcut = Gio.SimpleAction.new("listening", GLib.VariantType.new("s"))

        def invoke(_, arg):
            command = arg.get_string()
            if command in ("Previous", "Next", "PlayPause") and self.key:
                self.command(command)
            elif command in ("Styles", "Karaoke", "Show"):
                if self.mini:
                    self.mini.close()
                self.present()
                if command == "Styles":
                    self.mode_button.popup()
                if command == "Karaoke":
                    self.toggle_karaoke()

        self.shortcut.connect("activate", invoke)
        self.get_application().add_action(self.shortcut)

    def stop(self):
        if self.mac:
            self.mac.stop()
        if self.frame_timer:
            GLib.source_remove(self.frame_timer)
            self.frame_timer = 0
        self.clear_rims()
        for watch in self.rim_watch:
            Gio.bus_unwatch_name(watch)
        if getattr(self, "spotify_watch", None):
            self.spotify_watch.cancel()
        self.get_application().remove_action("lyric-layout")
        self.get_application().remove_action("listening")
        self.desktop_line()
        self.inhibit_idle(False)
        if self.volume_timeout:
            GLib.source_remove(self.volume_timeout)
        self.art.remove_tick_callback(self.art_clock)
        GLib.source_remove(self.timer)
        if self.light_timer:
            GLib.source_remove(self.light_timer)
        if self.proxy.get_name_owner():
            self.prop("GlowEnabled", "b", False)
        if not self.is_fullscreen() and not self.is_maximized():
            self.config.update(
                width=max(420, self.get_width()), height=max(440, self.get_height())
            )
        save(self.config)
        if self.child and self.child.poll() is None:
            self.child.terminate()
            self.child.wait()


def activate(app):
    if not app.get_active_window():
        window = Window(app)
        window.connect("close-request", lambda *_: window.stop())
    app.get_active_window().present()


if __name__ == "__main__":
    app = Gtk.Application(application_id="org.example.Halo1.Window")
    app.connect("activate", activate)
    app.run()
