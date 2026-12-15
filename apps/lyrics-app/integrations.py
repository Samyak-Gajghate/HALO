"""Player integrations. Never patch the listening application automatically."""

from configparser import ConfigParser, Error
from pathlib import Path
import os, shutil, io, zipfile
from gi.repository import GLib, Gio, Gtk
from stage import SCENES


def spotify_status():
    user = Path.home()
    tool = shutil.which("spicetify") or user / ".spicetify/spicetify"
    if not Path(tool).is_file():
        return "Spicetify not detected. Halo works independently."
    folder = Path(GLib.get_user_config_dir()) / "spicetify"
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(folder / "config-xpui.ini")
    except (OSError, ValueError, Error) as exc:
        return f"Unable to read Spicetify settings ({type(exc).__name__})"
    items = {k: v for section in config.sections() for k, v in config.items(section)}
    root = Path(items.get("spotify_path") or "/usr/share/spotify").expanduser()
    if (
        "/snap/" in str(root)
        or not root.exists()
        and Path("/snap/bin/spotify").exists()
    ):
        return "Snap Spotify detected. Spicetify needs the deb or Flatpak build."
    client = "Flatpak" if "flatpak" in str(root) else "Desktop"
    apps = items.get("custom_apps", "").split("|")
    theme = items.get("current_theme", "") or "default"
    access = (
        "Client files writable"
        if os.access(root / "Apps", os.W_OK)
        else "Client files unavailable or read-only"
    )
    return f"{client} Spotify · theme {theme}\nMarketplace {'configured' if 'marketplace' in apps else 'not configured'} · {access}"


def palette_snapshot(owner):
    schemes = dict(SCENES)
    if getattr(owner, "pixels", None) and not getattr(owner, "demo", False):
        from stage import rgb

        c = rgb(owner.accent)

        def color(base, span, channels):
            return "#" + "".join(f"{int(base + span * v):02x}" for v in channels)

        schemes["Album"] = (
            color(150, 105, c),
            color(16, 66, c),
            color(12, 32, reversed(c)),
        )
    return schemes


def theme_zip(schemes=None):
    ini = ConfigParser()
    for name, (accent, first, last) in (schemes or SCENES).items():
        ini[name.replace(" ", "-")] = {
            k: v.strip("#")
            for k, v in {
                "text": "ffffff",
                "subtext": "daddee",
                "main": last,
                "main-elevated": first,
                "highlight": first,
                "highlight-elevated": "445064",
                "sidebar": "10131c",
                "player": "10131c",
                "card": first,
                "shadow": "060710",
                "selected-row": "ccddee",
                "button": accent,
                "button-active": accent,
                "button-disabled": "707787",
                "tab-active": first,
                "notification": accent,
                "notification-error": "df6666",
                "misc": "bac8cd",
            }.items()
        }
    out = io.StringIO()
    ini.write(out)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("Halo/color.ini", out.getvalue())
        z.writestr(
            "Halo/user.css",
            """/* Halo • colour schemes for Spicetify */
.main-nowPlayingBar-container { background:linear-gradient(105deg,var(--spice-player),var(--spice-main)); }
.main-coverSlotCollapsed-container img { border-radius:10px; }
.main-playPauseButton-button { box-shadow:0 0 22px rgba(var(--spice-rgb-button),.26); }
.main-entityHeader-backgroundColor { background:linear-gradient(115deg,var(--spice-main),var(--spice-card)); }
""",
        )
        z.writestr(
            "Halo/README.md",
            """# Halo for Spicetify

This optional theme contains eleven colour schemes and CSS only. It does not install apps or extensions. The animated scenes run in Halo.
Extract Halo into the Themes folder alongside your Spicetify configuration. Keep a copy of your previous configuration. With a working Spicetify setup and writable Spotify client, select e.g. `spicetify config current_theme Halo color_scheme Nautilus`, then `spicetify apply`. Applying changes may restart Spotify. To revert, restore your previous configuration and reapply. See https://spicetify.app/docs/cli/commands for backup and recovery.
""",
        )
    return stream.getvalue()


class PlayerTools:
    def monitor_spotify(self):
        if getattr(self, "spotify_watch", None):
            self.spotify_watch.cancel()
            self.spotify_watch = None
        try:
            from spice import Client

            client = Client()
            if not client.info.is_file():
                return
            self.spotify_watch = Gio.File.new_for_path(
                str(client.root / "spotify")
            ).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.spotify_watch.connect(
                "changed",
                lambda *_: self.message(
                    "Spotify changed. Review your theme in Settings → Manage Spicetify."
                ),
            )
        except (Error, GLib.Error, OSError, ValueError):
            return

    def make_player_tools(self):
        self.sound = Gtk.MenuButton(
            icon_name="audio-volume-high-symbolic",
            tooltip_text="Volume and 15-second jumps",
        )
        self.header.insert_child_after(self.sound, self.mode_button)
        pop = Gtk.Popover()
        self.sound.set_popover(pop)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        pop.set_child(content)
        row = Gtk.Box(spacing=8)
        for t in (-15, 15):
            b = Gtk.Button(label=f"{t:+} s", hexpand=True)
            b.connect("clicked", lambda _, jump=t: self.jump(jump))
            row.append(b)
        content.append(row)
        self.volume_note = Gtk.Label(label="Player volume")
        content.append(self.volume_note)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.volume.set_size_request(226, -1)
        self.volume.set_draw_value(True)
        self.volume.set_digits(0)
        self.volume_changed = self.volume.connect("value-changed", self.set_volume)
        content.append(self.volume)
        pop.connect("show", self.get_volume)
        self.volume_timeout = 0

    def jump(self, delta):
        if self.demo:
            self.seek(self.position + delta)
        elif self.key:
            self.command("Seek", GLib.Variant("(x)", (int(delta * 1e6),)))

    def get_volume(self, *_):
        self.volume.set_sensitive(False)
        if self.demo or not self.key:
            self.volume_note.set_text(
                ("Use Mac volume" if self.mac else "Silent demo") if self.demo else "Waiting for music"
            )
            return
        self.volume_note.set_text("Reading player volume…")
        player = self.player

        def got(conn, result):
            if self.player != player or self.demo:
                return
            try:
                value = conn.call_finish(result).unpack()[0]
            except GLib.Error:
                self.volume_note.set_text("Player volume unavailable")
                return
            self.volume.handler_block(self.volume_changed)
            self.volume.set_value(min(100, max(0, round(value * 100))))
            self.volume.handler_unblock(self.volume_changed)
            self.volume_note.set_text("Player volume")
            self.volume.set_sensitive(True)

        self.proxy.get_connection().call(
            player,
            "/org/mpris/MediaPlayer2",
            "org.freedesktop.DBus.Properties",
            "Get",
            GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "Volume")),
            None,
            Gio.DBusCallFlags.NO_AUTO_START,
            1500,
            None,
            got,
        )

    def set_volume(self, slider):
        if self.demo or not self.key:
            return
        if self.volume_timeout:
            GLib.source_remove(self.volume_timeout)
        player = self.player
        value = slider.get_value() / 100

        def done(conn, result):
            try:
                conn.call_finish(result)
            except GLib.Error:
                self.volume_note.set_text("Volume is read-only")
                self.volume.set_sensitive(False)

        def send():
            self.volume_timeout = 0
            if self.player == player and not self.demo:
                self.proxy.get_connection().call(
                    player,
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties",
                    "Set",
                    GLib.Variant(
                        "(ssv)",
                        (
                            "org.mpris.MediaPlayer2.Player",
                            "Volume",
                            GLib.Variant("d", value),
                        ),
                    ),
                    None,
                    Gio.DBusCallFlags.NO_AUTO_START,
                    1500,
                    None,
                    done,
                )
            return False

        self.volume_timeout = GLib.timeout_add(85, send)

    def export_themes(self, *_):
        self.export = Gtk.FileChooserNative.new(
            "Export Halo colour schemes",
            self,
            Gtk.FileChooserAction.SAVE,
            "Save",
            "Cancel",
        )
        self.export.set_current_name("Halo-Spicetify.zip")

        def save(dialog, response):
            if response != Gtk.ResponseType.ACCEPT:
                return
            try:
                dialog.get_file().replace_contents(
                    theme_zip(palette_snapshot(self)),
                    None,
                    False,
                    Gio.FileCreateFlags.NONE,
                    None,
                )
            except GLib.Error as err:
                self.message(str(err))
            else:
                self.message("Theme ZIP saved")

        self.export.connect("response", save)
        self.export.show()

    def player_settings(self, row):
        prefix = "org.mpris.MediaPlayer2."
        try:
            names = (
                self.proxy.get_connection()
                .call_sync(
                    "org.freedesktop.DBus",
                    "/org/freedesktop/DBus",
                    "org.freedesktop.DBus",
                    "ListNames",
                    None,
                    None,
                    Gio.DBusCallFlags.NONE,
                    500,
                    None,
                )
                .unpack()[0]
            )
        except GLib.Error:
            names = []
        active = {
            name[len(prefix) :].split(".")[0]
            for name in names
            if name.startswith(prefix)
        }
        excluded = set(self.config.get("excluded", []))
        if not active and not excluded:
            row("Start a player and reopen Settings to choose playback sources.")
            return
        row("Playback sources · Music lighting still hears all system output")

        def changed(toggle, _, family):
            items = set(self.config.get("excluded", []))
            if toggle.get_active():
                items.discard(family)
            else:
                items.add(family)
            self.change("excluded", sorted(items))

        for family in sorted(active | excluded):
            switch = Gtk.Switch(active=family not in excluded)
            switch.connect("notify::active", changed, family)
            row(family + ("" if family in active else " · offline"), switch)
