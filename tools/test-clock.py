"""Run on a private session bus. No sound device or network required."""

import os
import subprocess
import tempfile
import time
from pathlib import Path

from gi.repository import Gio, GLib

name = "org.example.Halo1.Core"
path = "/org/example/Halo1/Core"
conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
frames = []


def until(predicate, timeout=4):
    end = time.monotonic() + timeout
    while not predicate():
        GLib.MainContext.default().iteration(False)
        time.sleep(0.002)
        assert time.monotonic() < end, frames[-4:]


def call(method, args=None):
    return conn.call_sync(
        name, path, name, method, args, None, Gio.DBusCallFlags.NONE, 1500, None
    ).unpack()


def receive(*args):
    pos, stamp, rate, playing = args[5].unpack()
    frames.append((time.monotonic(), pos, stamp / 1e6, playing))


conn.signal_subscribe(name, name, "ClockAnchor", path, None, 0, receive)
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(
        HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp, HALO_OFFLINE="1"
    )
    script = Path(tmp) / "zero"
    script.write_text(
        "zero on\nplay\nsleep 3950\nseeked 27000000\nsleep 850\npause\nsleep 1100\nplay\nsleep 2500\nzero off\nposition 44000000\nsleep 4000"
    )
    start = time.monotonic()
    fake = subprocess.Popen(["target/debug/halo-fake-player", script])
    daemon = subprocess.Popen(["target/debug/halod"])
    try:
        until(lambda: frames and frames[-1][3])
        key = call("GetNowPlaying")[0]["key"]
        call("ImportLyrics", GLib.Variant("(ss)", (key, "[00:01]Intro\n[00:14]Chorus")))
        until(lambda: frames[-1][0] > start + 2.6)
        active = [f for f in frames if f[3]]
        assert active[-1][1] > 2.1 and all(
            b[1] > a[1] for a, b in zip(active, active[1:])
        ), active
        assert all(0 <= t - stamp < 0.25 for t, _, stamp, _ in active)
        assert call("Doctor")[0]["timing"] == "Estimated"
        print("PASS continuous zero, shared monotonic clock")
        for pair in [("stale", 14000), (key, 3333)]:
            try:
                call("AlignLyrics", GLib.Variant("(st)", pair))
                raise AssertionError("invalid alignment accepted")
            except GLib.Error as exc:
                assert "Track or line changed" in str(exc)
        call("AlignLyrics", GLib.Variant("(st)", (key, 14000)))
        until(lambda: 14 <= frames[-1][1] < 15)
        print("PASS manual alignment and stale-line rejection")
        until(lambda: frames[-1][1] >= 27)
        delay = frames[-1][0] - start - 3.95
        assert 0 <= delay < 0.35, delay
        print(
            "PASS Seeked with zero Position, delay including startup",
            round(delay * 1000),
            "ms",
        )
        until(lambda: not frames[-1][3])
        stopped = frames[-1][1]
        assert 27.5 < stopped < 28.5
        until(lambda: frames[-1][3])
        assert abs(frames[-1][1] - stopped) < 0.1
        until(lambda: frames[-1][1] >= 44)
        assert call("Doctor")[0]["timing"] == "Player"
        print("PASS pause, resume and recovery of Position")
    finally:
        for p in (fake, daemon):
            p.terminate()
            p.wait()
