"""Tap-to-sync authoring. A draft stays local until explicitly applied."""

import bisect
import math
import re
import time
from gi.repository import Gtk, GLib, Gdk, Pango, PangoCairo


def stamp(ms):
    m, rem = divmod(ms, 60000)
    return f"{m:02d}:{rem // 1000:02d}.{rem % 1000:03d}"


class Draft:
    def __init__(self, text, words):
        if len(text.encode()) > 256 * 1024:
            raise ValueError("Use up to 256 KiB of plain lyrics.")
        self.lines = [s.strip() for s in text.splitlines() if s.strip()]
        if not self.lines:
            raise ValueError("Enter at least one lyric line.")
        self.words = words
        self.units = []
        self.times = []
        for i, line in enumerate(self.lines):
            if "<" in line or re.match(r"\[\d+:", line):
                raise ValueError("Paste plain words without timing tags or < signs.")
            parts = re.findall(r"\S+\s*", line) if words else [line]
            if len(line.encode()) + len(parts) * 16 > 8100:
                raise ValueError(f"Split line {i + 1} into shorter lines.")
            self.units.extend((i, part) for part in parts)
            if words:
                self.units.append((i, None))
        if len(self.units) > 16000:
            raise ValueError("Use fewer than 16,000 taps per draft.")

    def tap(self, ms):
        if ms < 0 or self.times and ms <= self.times[-1]:
            raise ValueError("Time must move forward. Undo a tap or wait for playback.")
        if len(self.times) < len(self.units):
            self.times.append(ms)

    def lrc(self):
        if len(self.times) != len(self.units):
            raise ValueError("Finish timing the remaining lyrics first.")
        result = []
        last = -1
        for (i, part), ms in zip(self.units, self.times):
            tag = stamp(ms)
            if i != last:
                result.append(f"[{tag}]")
                last = i
            result[-1] += (f"<{tag}>" if self.words else "") + (part or "")
        output = "\n".join(result) + "\n"
        if len(output.encode()) > 524288:
            raise ValueError("Timed lyrics exceed 512 KiB.")
        return output


class Timing(Gtk.Window):
    def __init__(self, owner):
        super().__init__(
            transient_for=owner,
            modal=True,
            destroy_with_parent=True,
            title="Halo · Time lyrics",
            default_width=620,
            default_height=520,
        )
        self.owner = owner
        self.key = owner.key
        self.draft = None
        self.held = False
        self.confirm = False
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.box, "set_margin_" + side)(24)
        self.set_child(self.box)

        def label(css):
            widget = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            widget.add_css_class(css)
            self.box.append(widget)
            return widget

        self.header = label("badge")
        self.header.set_text("LYRIC TIMING   /   " + owner.song.get_text())
        self.current = label("title")
        self.context = label("artist")
        self.bar = Gtk.ProgressBar()
        self.box.append(self.bar)
        self.strip = Gtk.DrawingArea(content_height=100)
        self.strip.set_draw_func(self.timeline)
        self.strip.add_tick_callback(self.pulse)
        self.box.append(self.strip)
        self.last_draw = 0
        self.entry = Gtk.TextView(
            wrap_mode=Gtk.WrapMode.WORD_CHAR,
            left_margin=12,
            top_margin=12,
            right_margin=12,
            bottom_margin=12,
        )
        self.entry.get_buffer().set_text(
            "\n".join(line["text"] for line in owner.lines)
        )
        self.scroll = Gtk.ScrolledWindow(vexpand=True, min_content_height=120)
        self.scroll.set_child(self.entry)
        self.box.append(self.scroll)
        self.mode = Gtk.DropDown.new_from_strings(["Word by word", "Line by line"])
        self.box.append(self.mode)
        self.info = Gtk.Label(wrap=True, xalign=0, max_width_chars=62)
        self.info.add_css_class("note")
        self.box.append(self.info)
        actions = Gtk.Box(spacing=8)
        self.box.append(actions)

        def button(name, callback):
            b = Gtk.Button(label=name)
            b.connect("clicked", callback)
            actions.append(b)
            return b

        self.edit = button("Edit text", self.back)
        self.undo = button("Undo", self.pop)
        self.play = button(
            "Play / pause",
            lambda *_: owner.command("PlayPause") if owner.key == self.key else None,
        )
        self.save = button("Save LRC", self.export)
        self.action = button("Start", self.advance)
        self.action.add_css_class("primary")
        self.action.set_hexpand(True)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.press)
        keys.connect("key-released", self.release)
        self.add_controller(keys)
        self.connect("notify::is-active", lambda *_: setattr(self, "held", False))
        self.render()

    def position(self):
        w = self.owner
        if w.key != self.key or w.demo or not w.anchor:
            return None
        pos, base, rate, playing = w.anchor
        age = time.monotonic() - base
        if age > 1:
            return None
        return (
            round((pos + (age * rate if playing else 0)) * 1000)
            - w.config.get("global", 0)
            - w.config.get(w.track_pref(), 0)
        )

    def pulse(self, area, clock):
        now = clock.get_frame_time()
        if now - self.last_draw > (33000 if self.owner.motion() else 500000):
            self.last_draw = now
            area.queue_draw()
        return True

    def timeline(self, area, c, width, height):
        d = self.draft
        if not d:
            return
        pos = self.position()
        color = Gdk.RGBA()
        color.parse(self.owner.accent)
        rgb = (color.red, color.green, color.blue)
        c.set_source_rgba(0.03, 0.04, 0.09, 0.78)
        c.paint()

        def text(value, x, y, ink, limit):
            layout = area.create_pango_layout(value)
            layout.set_width(max(1, int(limit)) * Pango.SCALE)
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            layout.set_font_description(Pango.FontDescription("Sans Bold 10"))
            c.set_source_rgb(*ink)
            c.move_to(x, y)
            PangoCairo.show_layout(c, layout)

        if pos is None:
            text("Waiting for the player…", 14, 36, rgb, width - 28)
            return
        pos = max(0, pos)
        anchor = pos if self.owner.motion() else (d.times[-1] if d.times else 0)
        x0 = width * 0.74
        scale = width / 4500
        text(stamp(pos), 12, 8, rgb, 120)
        text("TAPS   /   " + str(len(d.times)), width - 124, 8, (0.82, 0.84, 0.94), 120)
        for ms in range(anchor // 100 * 100 - 3400, anchor + 1300, 100):
            if ms < 0:
                continue
            x = x0 + (ms - anchor) * scale
            c.set_source_rgba(0.78, 0.83, 1, 0.45 if ms % 500 == 0 else 0.14)
            c.rectangle(x, 74, 1, 15 if ms % 500 == 0 else 6)
            c.fill()
        lo = bisect.bisect_left(d.times, anchor - 4400)
        hi = bisect.bisect_right(d.times, anchor + 1300)
        for n in range(lo, hi):
            ms = d.times[n]
            x = x0 + (ms - anchor) * scale
            room = (d.times[n + 1] - ms) * scale if n + 1 < len(d.times) else width - x
            word = d.units[n][1]
            c.set_source_rgba(*rgb, 0.85 if word else 0.38)
            c.rectangle(x, 35, 2, 40)
            c.fill()
            if room > 17:
                text(word or "End", x + 6, 43, (0.96, 0.96, 1), room - 9)
        c.set_source_rgb(*rgb)
        c.move_to(x0 - 5, 26)
        c.line_to(x0 + 5, 26)
        c.line_to(x0, 33)
        c.fill()
        r = 4
        if d.times and self.owner.motion():
            r += 6 * math.exp(-abs(pos - d.times[-1]) / 140)
        c.arc(x0, 75, r, 0, math.tau)
        c.fill()

    def press(self, _, key, code, state):
        if self.draft and key == Gdk.KEY_space:
            if not self.held and len(self.draft.times) < len(self.draft.units):
                self.advance()
            self.held = True
            return True
        if self.draft and key == Gdk.KEY_BackSpace:
            self.pop()
            return True
        return False

    def release(self, _, key, *args):
        if key == Gdk.KEY_space:
            self.held = False

    def back(self, *_):
        if self.draft.times and self.edit.get_label() != "Clear taps?":
            self.edit.set_label("Clear taps?")
            return
        if getattr(self, "original", None) is not None:
            self.entry.set_editable(True)
            self.entry.set_cursor_visible(True)
            self.entry.get_buffer().set_text(self.original)
        self.draft = None
        self.render()

    def pop(self, *_):
        if self.draft and self.draft.times:
            self.draft.times.pop()
            self.render()

    def render(self):
        self.confirm = False
        self.edit.set_label("Edit text")
        d = self.draft
        self.scroll.set_visible(not d)
        self.mode.set_visible(not d)
        self.bar.set_visible(bool(d))
        self.strip.set_visible(bool(d))
        self.undo.set_visible(bool(d))
        self.edit.set_visible(bool(d))
        self.save.set_visible(bool(d and len(d.times) == len(d.units)))
        if not d:
            self.current.set_text("Give each lyric a time")
            self.context.set_text("Paste plain lyrics or edit the current lines.")
            self.info.set_text(
                "Use one line per phrase. Words are separated by spaces. Start before the first vocal."
            )
            self.action.set_label("Start")
            return
        n = len(d.times)
        self.bar.set_fraction(n / len(d.units))
        self.undo.set_sensitive(bool(n))
        if n == len(d.units):
            self.current.set_text("Ready to sing along")
            self.context.set_text(
                f"{len(d.lines)} lines   ·   {stamp(d.times[0])}  –  {stamp(d.times[-1])}"
            )
            self.entry.get_buffer().set_text(d.lrc())
            self.entry.set_cursor_visible(False)
            self.entry.set_editable(False)
            self.scroll.set_visible(True)
            self.info.set_text(
                "Save a separate LRC or replace this track’s cached lyrics. Translation and voice annotations are not included."
            )
            self.action.set_label("Apply")
        else:
            i, part = d.units[n]
            self.current.set_text(part.strip() if part else "End of phrase")
            self.context.set_text(
                d.lines[i]
                if d.words
                else (d.lines[i + 1] if i + 1 < len(d.lines) else "Last line")
            )
            self.action.set_label("Tap  ·  Space")
            self.info.set_text(
                f"Line {i + 1} of {len(d.lines)}   ·   "
                + (f"Last tap {stamp(d.times[-1])}\n" if n else "First tap pending\n")
                + (
                    "Tap each word, then tap once when the phrase ends."
                    if d.words
                    else "Tap when the current line begins."
                )
                + " Backspace undoes a tap."
            )

    def advance(self, *_):
        w = self.owner
        try:
            if w.key != self.key or w.demo:
                raise ValueError(
                    "The track changed. Return to the original song to continue."
                )
            if not self.draft:
                buf = self.entry.get_buffer()
                self.original = buf.get_text(*buf.get_bounds(), True)
                self.draft = Draft(self.original, self.mode.get_selected() == 0)
            elif len(self.draft.times) == len(self.draft.units):
                if not self.confirm:
                    self.action.set_label("Confirm")
                    self.confirm = True
                    return
                w.call(
                    "ImportLyrics", GLib.Variant("(ss)", (self.key, self.draft.lrc()))
                )
                self.close()
                w.message("Timed lyrics saved for this track")
                return
            else:
                if not w.anchor or not w.anchor[3]:
                    raise ValueError("Start playback before tapping.")
                ms = self.position()
                if ms is None:
                    raise ValueError("Waiting for a fresh playback position.")
                self.draft.tap(ms)
            self.render()
        except (ValueError, GLib.Error) as exc:
            self.info.set_text(str(exc))

    def export(self, *_):
        data = self.draft.lrc()
        self.dialog = Gtk.FileChooserNative.new(
            "Save timed lyrics", self, Gtk.FileChooserAction.SAVE, "Save", "Cancel"
        )
        self.dialog.set_current_name("lyrics.lrc")

        def write(dialog, response):
            if response == Gtk.ResponseType.ACCEPT:
                try:
                    with open(
                        dialog.get_file().get_path(), "x", encoding="utf-8"
                    ) as out:
                        out.write(data)
                    self.info.set_text("Saved a separate LRC file.")
                except (OSError, TypeError) as exc:
                    self.info.set_text(f"Choose a new local file. {exc}")

        self.dialog.connect("response", write)
        self.dialog.show()
