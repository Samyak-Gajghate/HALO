"""Frequency routing, motion safety, packet and transparency checks."""

import cairo
from gi.repository import GLib
import sys
import time

sys.path.insert(0, "apps/lyrics-app")
from rims import packet as encode, PATTERNS, EdgeMotion, FRAME_SIG, paint_frame

opts = {"enabled": True, "colors": ["#00ffcc", "#fb449a"], "gain": 1}


def frame(engine, i, pattern="Prism", band=1, volume=0.95, **extras):
    return engine.step(
        i / 30,
        {**opts, "pattern": pattern, **extras},
        [volume if j == band else 0 for j in range(10)],
        volume,
        1 if i % 15 == 0 else 0,
        120,
        i // 15,
    )


def power(events, idx):
    return sum(e[-1] for e in events if e[0] == idx)


def draw(events):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
    paint_frame(cairo.Context(surface), 960, 540, 0.08, events)
    return surface.get_data()


def opacity(data, x, y):
    return data[4 * (x + 960 * y) + 3]


for freq, side, opposite in [(1, 2, 0), (9, 0, 2), (4, 3, 1), (6, 1, 3)]:
    engine = EdgeMotion()
    for i in range(30):
        packet = frame(engine, i, band=freq)
    assert power(packet, side) > power(packet, opposite) * 1.5
    data = draw(packet)
    assert opacity(data, 480, 270) == 0
    if side == 2:
        assert opacity(data, 360, 535) > opacity(data, 360, 4)
    for i in range(30, 105):
        packet = frame(engine, i, volume=0)
    assert packet == []
print("PASS: low/mid/high routing, transparent centre and fade after silence")
for p in PATTERNS:
    e = EdgeMotion()
    start = time.perf_counter()
    for i in range(60):
        packet = frame(e, i, p)
        assert len(packet) <= 96
        encoded = encode(packet)
        if i == 20:
            assert encoded.unpack()[0] == packet
            assert encoded.equal(GLib.Variant(FRAME_SIG, (packet,)))
            assert encoded.is_normal_form()
        if i == 20:
            before = bytes(draw(packet))
    if p != "Classic":
        assert before != bytes(draw(packet))
    assert not frame(e, 61, p, enabled=False)
    e = EdgeMotion()
    still = frame(e, 0, p, mode="Still")
    assert still == frame(e, 20, p, mode="Still")
    assert still == frame(e, 21, p, mode="Flow", comfort=True)
    assert all(event[0] == 0 for event in frame(e, 22, p, edges=["top"]))
    print(
        "PASS",
        p,
        "· frame and packet",
        round((time.perf_counter() - start) * 1000 / 60, 2),
        "ms",
    )
