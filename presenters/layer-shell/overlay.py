"""Optional Wayland presenter for systems with GTK4 Layer Shell."""

import json
import os
import sys
import ctypes
import math
import time

if (
    os.getenv("XDG_SESSION_TYPE") != "wayland"
    or "GNOME" in os.getenv("XDG_CURRENT_DESKTOP", "").upper()
):
    sys.exit(
        "Use the GNOME extension on GNOME. Other desktops require Wayland layer shell."
    )
try:
    ctypes.CDLL("libgtk4-layer-shell.so.0", mode=ctypes.RTLD_GLOBAL)
    import gi
    import cairo

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell as Layer, Gtk, Gdk, Gio, GLib
except (OSError, ImportError, ValueError):
    sys.exit(
        "Install GTK4 Layer Shell with introspection, python3-gi-cairo and python3-cairo."
    )
if "paint_frame" not in globals():
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/lyrics-app"))
    from rims import paint_frame, FRAME_SIG
BUS = "org.example.Halo1.Core"


class Glow(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.example.Halo1.Edges")
        self.options = {}
        self.frames = []
        self.last_frame = 0
        self.caption = ""
        self.caption_time = 0
        self.caption_display = 0
        self.color = "#91ebdb"
        self.pulse = 0
        self.power = 0

    def do_activate(self):
        if self.get_windows():
            return
        if not Layer.is_supported():
            sys.exit("Layer shell unavailable.")
        self.display = Gdk.Display.get_default()
        css = Gtk.CssProvider()
        css.load_from_data(
            b"window {background: transparent;} .halo-caption {background:rgba(9,10,19,.8);color:white;font-size:22px;font-weight:bold;border-radius:18px;padding:12px 24px;}"
        )
        Gtk.StyleContext.add_provider_for_display(self.display, css, 600)
        self.monitors = self.display.get_monitors()
        self.monitors.connect("items-changed", self.rebuild)
        self.rebuild()
        self.proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            None,
            BUS,
            "/org/example/Halo1/Core",
            BUS,
            None,
        )
        self.proxy.get_connection().signal_subscribe(
            "org.example.Halo1.Window",
            "org.example.Halo1.Window",
            None,
            "/org/example/Halo1/Window",
            None,
            Gio.DBusSignalFlags.NONE,
            self.window_signal,
        )
        self.proxy.connect("g-signal", self.signal)
        self.proxy.connect("notify::g-name-owner", self.ready)
        self.ready()
        GLib.timeout_add(80, self.idle_light)

    def window_signal(self, conn, sender, path, iface, name, args):
        if name == "RimFrame" and args.get_type_string() == FRAME_SIG:
            if args.get_child_value(0).n_children() > 96:
                return
            self.frames = args.unpack()[0]
            self.last_frame = time.monotonic()
            for win in self.get_windows():
                win.canvas.queue_draw()
        elif name == "Caption" and args.get_type_string() == "(si)":
            self.caption, self.caption_display = args.unpack()
            self.caption_time = time.monotonic()
            self.update_caption()

    def update_caption(self):
        for win in self.get_windows():
            text = (
                self.caption
                if self.caption_display in (0, win.canvas.display_number)
                else ""
            )
            win.caption.set_text(text[:250])
            win.caption.set_visible(bool(text))

    def ready(self, *_):
        self.frames = []
        self.caption = ""
        self.update_caption()
        self.pulse = 0
        self.power = 0
        for w in self.get_windows():
            w.queue_draw()
        if self.proxy.get_name_owner():
            self.proxy.call(
                "PresenterReady", None, Gio.DBusCallFlags.NONE, 1000, None, None
            )

    def rebuild(self, *_):
        for w in self.get_windows():
            w.destroy()
        for idx, m in enumerate(self.monitors):
            w = Gtk.ApplicationWindow(
                application=self, decorated=False, focusable=False
            )
            Layer.init_for_window(w)
            Layer.set_monitor(w, m)
            Layer.set_layer(w, Layer.Layer.TOP)
            Layer.set_keyboard_mode(w, Layer.KeyboardMode.NONE)
            Layer.set_exclusive_zone(w, -1)
            for e in (
                Layer.Edge.LEFT,
                Layer.Edge.RIGHT,
                Layer.Edge.TOP,
                Layer.Edge.BOTTOM,
            ):
                Layer.set_anchor(w, e, True)
            area = Gtk.DrawingArea()
            area.display_number = idx + 1
            area.set_draw_func(self.draw)
            overlay = Gtk.Overlay()
            overlay.set_child(area)
            w.canvas = area
            w.caption = Gtk.Label(
                halign=Gtk.Align.CENTER,
                valign=Gtk.Align.END,
                margin_bottom=86,
                wrap=True,
                justify=Gtk.Justification.CENTER,
                max_width_chars=56,
                can_target=False,
                visible=False,
            )
            w.caption.add_css_class("halo-caption")
            overlay.add_overlay(w.caption)
            w.set_child(overlay)
            w.connect(
                "realize",
                lambda win: win.get_surface().set_input_region(cairo.Region()),
            )
            w.set_visible(True)
        self.update_caption()

    def idle_light(self):
        if self.caption and time.monotonic() - self.caption_time > 2.6:
            self.caption = ""
            self.update_caption()
        if self.options.get("frames"):
            if self.frames and time.monotonic() - self.last_frame > 1.8:
                self.frames = []
                for win in self.get_windows():
                    win.canvas.queue_draw()
            return True
        mode = self.options.get("mode", "Music")
        if (
            self.proxy.get_name_owner()
            and self.options.get("enabled")
            and mode != "Music"
        ):
            value = 0.48
            if mode != "Still" and not self.options.get("comfort"):
                value += 0.19 * math.sin(
                    time.monotonic() * (0.28 if mode == "Idle" else 1.28)
                )
            if self.power != value:
                self.power = value
                for w in self.get_windows():
                    w.queue_draw()
        return True

    def signal(self, proxy, sender, name, args):
        if self.options.get("frames") and name in ("Rhythm", "Spectrum"):
            return
        if name == "Rhythm":
            self.pulse = args.unpack()[1]
            return
        if name == "Spectrum" and self.options.get("mode", "Music") == "Music":
            level = args.unpack()[1]
            self.power = (
                min(1, 0.18 + 0.4 * level + 0.36 * self.pulse) if level > 0.012 else 0
            )
        elif name == "PaletteChanged":
            data = args.unpack()[0]
            self.power = 0
            self.options = json.loads(data["settings"])
            self.color = json.loads(data["json"])["glow_core"]
        else:
            return
        for w in self.get_windows():
            w.queue_draw()

    def draw(self, area, cr, w, h):
        if (
            self.options.get("display")
            and self.options["display"] != area.display_number
        ):
            return
        if self.options.get("frames"):
            if self.options.get("enabled"):
                paint_frame(cr, w, h, self.options.get("thickness", 0.03), self.frames)
            return
        if not self.options.get("enabled") or self.power < 0.02:
            return
        rgb = Gdk.RGBA()
        if not rgb.parse(self.color):
            return
        strength = (
            0.2
            if self.options.get("comfort")
            or not Gtk.Settings.get_default().get_property("gtk-enable-animations")
            else 0.2 + 0.33 * self.power
        )
        strength *= min(1, max(0, self.options.get("gain", 0.7)))
        size = min(w, h) * min(0.08, max(0.01, self.options.get("thickness", 0.03)))
        for edge, xy in {
            "left": (0, 0, size, 0),
            "right": (w, 0, w - size, 0),
            "top": (0, 0, 0, size),
            "bottom": (0, h, 0, h - size),
        }.items():
            if edge not in self.options.get("edges", []):
                continue
            if self.options.get("colors"):
                if not rgb.parse(
                    self.options["colors"][int(edge in ("right", "bottom"))]
                ):
                    continue
            gradient = cairo.LinearGradient(*xy)
            for stop, alpha in [
                (0, self.options.get("core", 0.6)),
                (0.1, self.options.get("halo", 0.4)),
                (1, 0),
            ]:
                gradient.add_color_stop_rgba(
                    stop, rgb.red, rgb.green, rgb.blue, strength * min(1, max(0, alpha))
                )
            cr.set_source(gradient)
            cr.paint()


Glow().run()
