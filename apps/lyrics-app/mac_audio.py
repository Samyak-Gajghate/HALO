"""Mac audio output. Only the Mac audio toggle starts the private Core Audio tap."""
import json
import os
from pathlib import Path
import subprocess
import time

from gi.repository import Gtk

TARGET = Path(__file__).resolve().parents[2] / "target"
HELPER = TARGET / "halo-audio-mac"


def close_process(process):
    if process is None:
        return
    if process.stdin:
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass
    try:
        process.wait(timeout=0.3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    if process.stdout:
        process.stdout.close()


class MacAudio:
    def __init__(self, window):
        self.window = window
        self.player = self.tap = self.meter = None
        self.live = False
        self.button = Gtk.ToggleButton(label="Mac audio")
        self.button.set_tooltip_text(
            "React to YouTube and other Mac output. Analyzes all apps locally. "
            "No microphone, recording files or uploads."
        )
        self.button.connect("toggled", self.toggle)
        window.header.insert_child_after(self.button, window.preview)

    def demo(self):
        w = self.window
        if not w.demo:
            close_process(self.player)
            self.player = None
            return
        if self.button.get_active():
            self.button.set_active(False)
        try:
            if self.player is None:
                self.player = subprocess.Popen(
                    [HELPER, TARGET / "last-light.wav"], stdin=subprocess.PIPE, text=True
                )
            command = "play" if w.anchor[3] else "pause"
            self.player.stdin.write(f"{command} {w.anchor[0]}\n")
            self.player.stdin.flush()
        except OSError:
            w.artist.set_text("Demo audio unavailable · restart with Launch-HALO")

    def toggle(self, button):
        w = self.window
        if not button.get_active():
            self.stop()
            w.reset_rhythm()
            w.illuminate(0)
            if not w.demo:
                w.refresh()
            return
        if w.demo:
            w.toggle_demo()
        self.pending = b""
        self.last_sound = 0
        self.started = time.monotonic()
        try:
            self.tap = subprocess.Popen([HELPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            self.meter = subprocess.Popen(
                [TARGET / "debug/examples/preview"], stdin=self.tap.stdout, stdout=subprocess.PIPE
            )
            self.tap.stdout.close()
            os.set_blocking(self.meter.stdout.fileno(), False)
            self.display()
        except OSError:
            self.failed()

    def failed(self):
        self.button.set_active(False)
        self.window.rows[1].set_text("Check System Audio Recording permission, then retry Mac audio")
        self.window.status.set_text("Mac audio unavailable")

    def display(self):
        w = self.window
        w.song.set_text("Mac audio")
        w.artist.set_text("YouTube and other apps · system output")
        w.badge.set_text("LIVE AUDIO" if self.live else "LISTENING")
        w.rows[1].set_text("" if self.live else "Play a video or song on your Mac")
        w.status.set_text("Following audio" if self.live else "Waiting for sound")

    def poll(self):
        if self.player is not None and self.player.poll() is not None:
            close_process(self.player)
            self.player = None
            self.window.artist.set_text("Demo audio stopped · restart demo")
        if self.meter is None:
            return
        if self.tap.poll() is not None or self.meter.poll() is not None:
            self.failed()
            return
        now = time.monotonic()
        w = self.window
        block = self.meter.stdout.read(65536)
        if block:
            *frames, self.pending = (self.pending + block).split(b"\n")
            for frame in frames:
                bands, level, hit, pulse, bpm = json.loads(frame)
                if level > 0.018:
                    self.last_sound = now
                if w.motion():
                    w.bands = bands
                    w.rhythm(hit, pulse, bpm)
                w.illuminate(level)
        live = now - self.last_sound < 0.35
        if self.live != live:
            self.live = live
            if not live:
                w.reset_rhythm()
                w.illuminate(0)
            self.display()
        if not self.last_sound and now - self.started > 6:
            w.rows[1].set_text("No signal · check playback and System Audio Recording permission")

    def stop(self):
        close_process(self.player)
        close_process(self.tap)
        close_process(self.meter)
        self.player = self.tap = self.meter = None
        self.live = False
