"""Window lighting controls and sample-driven motion response."""

import math
import time
from rims import EdgeMotion, PATTERNS, packet, paint_frame
from gi.repository import Gtk, Gdk, GLib, Gio
from desktop import save


MODES = ["Music", "Idle", "Flow", "Still"]


class Lights:
    def init_lights(self):
        self.demo = False
        self.reset_rhythm()
        self.light_timer = 0
        self.light_level = 0.0
        self.light_phase = 0.0
        self.edge_driver = EdgeMotion()
        self.sources = []
        self.frame_timer = 0
        self.rim_targets = set()
        self.rim_watch = []
        self.sent_at = 0.0
        for service in ("org.gnome.Shell", "org.example.Halo1.Edges"):

            def appeared(conn, name, owner):
                self.rim_targets.add(name)
                self.sent_at = 0.0

            self.rim_watch.append(
                Gio.bus_watch_name(
                    Gio.BusType.SESSION,
                    service,
                    Gio.BusNameWatcherFlags.NONE,
                    appeared,
                    lambda conn, name: self.rim_targets.discard(name),
                )
            )
        self.light_canvas = Gtk.DrawingArea(can_target=False)
        overlay = Gtk.Overlay()
        overlay.set_child(self.edge)
        overlay.add_overlay(self.light_canvas)
        self.light_canvas.set_draw_func(self.paint_light)
        self.set_child(overlay)

    def reset_rhythm(self):
        self.pulse = 0.0
        self.signal_time = 0.0
        self.bpm = 0.0
        self.energy = 0.0
        self.strike = -10.0
        self.hit_count = 0
        self.beat_phase = 0.0

    def audio_active(self):
        return (
            bool(self.config.get("glow"))
            and self.config.get("light_mode", "Music") == "Music"
        )

    def rhythm(self, attack, pulse, bpm):
        if self.demo or not (self.audio_active() or (self.mac and self.mac.meter)):
            return
        self.pulse = pulse
        self.bpm = bpm
        self.signal_time = time.monotonic()
        if attack:
            self.strike = self.signal_time
            self.hit_count += 1

    def music_frame(self, dt):
        if self.demo:
            self.pulse = math.exp(-(self.position % 0.5) / 0.155)
            self.bpm = 120
            self.beat_phase = (self.position % 0.5) * 2
        elif (self.audio_active() or (self.mac and self.mac.live)) and time.monotonic() - self.signal_time < 0.38:
            self.beat_phase = min(
                1.0, (time.monotonic() - self.strike) * (self.bpm or 120) / 60
            )
        else:
            self.pulse = self.bpm = 0.0
            self.beat_phase = 1.0
            self.bands = [0.0] * 10
        if self.demo or self.audio_active() or (self.mac and self.mac.live):
            # Accents advance the trajectories without jumping backwards on missed beats.
            speed = max(0.63, min(1.55, self.bpm / 120)) if self.bpm else 1.0
            self.visual_time += dt * self.speed * speed * (0.56 + 1.45 * self.pulse)
        else:
            self.visual_time += dt * self.speed

    def configure_lights(self, row):
        self.sync_readout = Gtk.Label(xalign=0)
        self.sync_readout.add_css_class("badge")
        row("Audio", self.sync_readout)
        mode = Gtk.DropDown.new_from_strings(MODES)
        mode.set_selected(MODES.index(self.config.get("light_mode", "Music")))
        mode.connect(
            "notify::selected",
            lambda w, _: self.change("light_mode", MODES[w.get_selected()]),
        )
        row("Edge animation", mode)
        pattern = Gtk.DropDown.new_from_strings(PATTERNS)
        selected = self.config.get("pattern", "Prism")
        pattern.set_selected(PATTERNS.index(selected) if selected in PATTERNS else 0)
        pattern.connect(
            "notify::selected",
            lambda w, _: self.change("pattern", PATTERNS[w.get_selected()]),
        )
        row("Light pattern", pattern)
        row(
            "Prism separates low and high notes. Orbit sends two trails around the screen. Echo follows drum hits. Silk weaves the bands together."
        )
        over = Gtk.Switch(active=bool(self.config.get("over_fullscreen")))
        over.connect(
            "notify::active",
            lambda b, _: self.change("over_fullscreen", b.get_active()),
        )
        row("Show over fullscreen · GNOME", over)
        idle = Gtk.Switch(active=bool(self.config.get("ambient_pause")))
        idle.connect(
            "notify::active", lambda b, _: self.change("ambient_pause", b.get_active())
        )
        row("Dim glow on pause", idle)
        custom = Gtk.Switch(active=bool(self.config.get("manual_color")))
        custom.connect(
            "notify::active", lambda w, _: self.change("manual_color", w.get_active())
        )
        row("Override album colours", custom)
        colors = Gtk.Box(spacing=10)
        for k, default in [("light_a", "#76f5ff"), ("light_b", "#f597fd")]:
            rgba = Gdk.RGBA()
            rgba.parse(self.config.get(k, default))
            btn = Gtk.ColorButton(rgba=rgba, use_alpha=False)
            btn.connect("color-set", self.pick_color, k, custom)
            colors.append(btn)
        row("Gradient", colors)
        single = Gtk.Switch(active=bool(self.config.get("solid")))
        single.connect(
            "notify::active", lambda b, _: self.change("solid", b.get_active())
        )
        row("Single colour", single)
        monitors = self.get_display().get_monitors()
        names = ["All monitors"] + [
            f"{i + 1} · {m.get_model() or 'Display'}" for i, m in enumerate(monitors)
        ]
        display = Gtk.DropDown.new_from_strings(names)
        display.set_selected(min(len(names) - 1, self.config.get("display", 0)))
        display.connect(
            "notify::selected", lambda b, _: self.change("display", b.get_selected())
        )
        row("Desktop display", display)
        follow = Gtk.Switch(active=bool(self.config.get("follow")))
        follow.connect(
            "notify::active", lambda b, _: self.change("follow", b.get_active())
        )
        row("Follow focused window · GNOME", follow)
        for key, title, low, hi, step, initial in [
            ("brightness", "Brightness (%)", 0, 100, 5, 70),
            ("width_pct", "Width (%) · 0 follows pack", 0, 8, 1, 0),
            ("impact", "Beat response (%)", 0, 150, 5, 100),
        ]:
            spin = Gtk.SpinButton.new_with_range(low, hi, step)
            spin.set_value(self.config.get(key, initial))
            spin.connect("value-changed", self.adjust_light, key)
            row(title, spin)
        if hasattr(self, "anchor"):
            self.update_readout()

    def adjust_light(self, spin, key):
        self.config[key] = spin.get_value_as_int()
        if self.light_timer:
            GLib.source_remove(self.light_timer)

        def flush():
            self.light_timer = 0
            save(self.config)
            if self.proxy.get_name_owner():
                self.style()
            return False

        self.light_timer = GLib.timeout_add(130, flush)

    def pick_color(self, button, key, custom):
        color = button.get_rgba()
        self.config[key] = "#" + "".join(
            f"{round(x * 255):02x}" for x in (color.red, color.green, color.blue)
        )
        if custom.get_active():
            self.change(key, self.config[key])
        else:
            custom.set_active(True)

    def light_options(self):
        glow = self.library[self.pack]["glow"]
        out = {k: glow[k] for k in ["core", "halo", "thickness", "edges"]}
        out["edges"] = out["edges"][:4]
        if self.config.get("width_pct"):
            out["thickness"] = self.config["width_pct"] / 100
        out.update(
            comfort=not self.motion(),
            mode=self.config.get("light_mode", "Music"),
            enabled=bool(self.config.get("glow")),
            pattern=self.config.get("pattern", "Prism"),
            impact=self.config.get("impact", 100) / 100,
            fullscreen=bool(self.config.get("over_fullscreen")),
            frames=True,
            follow=bool(self.config.get("follow")),
            gain=self.config.get("brightness", 70) / 100,
        )
        if self.config.get("manual_color"):
            out["colors"] = [
                self.config.get("light_a", "#76f5ff"),
                self.config.get("light_b", "#f597fd"),
            ]
        out["display"] = self.config.get("display", 0)
        out["solid"] = bool(self.config.get("solid"))
        if out["solid"] and "colors" in out:
            out["colors"][1] = out["colors"][0]
        return out

    def update_readout(self):
        if self.demo:
            label = "Demo · 120 BPM"
        elif self.mac and self.mac.meter:
            label = "Mac audio · live" if self.mac.live else "Waiting for Mac audio"
        elif not self.audio_active():
            label = "Monitor off"
        elif not self.key or not self.anchor or not self.anchor[3]:
            label = "Waiting for playback"
        elif time.monotonic() - self.signal_time > 0.6:
            label = "No output signal"
        elif self.energy < 0.015:
            label = "Silence"
        elif self.bpm:
            label = f"Live · ≈ {round(self.bpm)} BPM"
        else:
            label = "Live · tracking rhythm"
        self.sync_readout.set_text(label)

    def illuminate(self, level):
        self.energy = level
        if self.audio_active():
            self.light_level = (
                0.0
                if level < 0.012
                else (
                    0.27
                    if not self.motion()
                    else min(1, 0.18 + 0.4 * level + 0.36 * self.pulse)
                )
            )
        elif not self.config.get("glow"):
            self.light_level = 0.0
        self.ensure_rims()

    def ambient(self):
        if not self.config.get("glow"):
            return
        if self.audio_active():
            if (
                not self.demo
                and time.monotonic() - self.signal_time > 0.6
                and self.light_level
            ):
                self.illuminate(0)
            return
        mode = self.config.get("light_mode")
        value = 0.48
        if self.motion() and mode != "Still":
            self.light_phase = time.monotonic() * (0.28 if mode == "Idle" else 1.28)
            value += 0.19 * math.sin(self.light_phase)
        if self.light_level != value:
            self.light_level = value
            self.light_canvas.queue_draw()

    def ensure_rims(self):
        if self.config.get("glow"):
            if not self.frame_timer:
                self.frame_timer = GLib.timeout_add(
                    40, self.rim_frame, priority=GLib.PRIORITY_DEFAULT_IDLE
                )
        elif self.frame_timer:
            GLib.source_remove(self.frame_timer)
            self.frame_timer = 0
            self.clear_rims()

    def clear_rims(self):
        self.edge_driver = EdgeMotion()
        self.sources = []
        self.light_canvas.queue_draw()
        self.send_rims([])

    def send_rims(self, sources):
        if not getattr(self, "proxy", None) or not self.rim_targets:
            return
        message = packet(sources)
        for name in self.rim_targets:
            self.proxy.get_connection().emit_signal(
                name,
                "/org/example/Halo1/Window",
                "org.example.Halo1.Window",
                "RimFrame",
                message,
            )

    def rim_frame(self):
        now = time.monotonic()
        opt = self.light_options()
        opt.setdefault(
            "colors",
            getattr(
                self, "edge_palette", [self.accent, getattr(self, "soft", self.accent)]
            ),
        )
        playing = bool((self.anchor and self.anchor[3]) or (self.mac and self.mac.live))
        live = playing and (self.demo or now - self.signal_time < 0.6)
        serial = int(self.position * 2) if self.demo else self.hit_count
        level = (0.49 + self.pulse * 0.38 if self.demo else self.energy) if live else 0
        if self.audio_active() and not playing and self.config.get("ambient_pause"):
            opt.update(mode="Still", gain=opt["gain"] * 0.42)
        if self.demo and not opt.get("solid") and not self.config.get("manual_color"):
            opt["colors"] = [self.color, "#bb8aff"]
        sources = self.edge_driver.step(
            now,
            opt,
            self.bands if live else [0.0] * 10,
            level,
            self.pulse if live else 0,
            self.bpm,
            serial,
        )
        changed = sources != self.sources
        if changed:
            self.sources = sources
            self.light_canvas.queue_draw()
        if changed or sources and now - self.sent_at > 0.75:
            self.send_rims(sources)
            self.sent_at = now
        return True

    def paint_light(self, area, cr, w, h):
        if self.sources and self.config.get("glow"):
            paint_frame(cr, w, h, self.light_options()["thickness"], self.sources)
