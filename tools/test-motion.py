"""Exercise all scene renderers without a display or an audio device."""

import sys
from pathlib import Path
from hashlib import sha256
import cairo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/lyrics-app"))
import motion


def frame(name, time, level, w=480, h=202):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    motion.draw(cairo.Context(surface), w, h, name, time, [level] * 10)
    surface.flush()
    assert min(bytes(surface.get_data())[3::4]) == 255, (name, "transparency")
    return sha256(surface.get_data()).digest()


for name in motion.THEMES:
    base = frame(name, 2, 0)
    assert base == frame(name, 2, 0), name
    assert base != frame(name, 2.5, 0), name
    assert base != frame(name, 2, 1), name
    for w, h in ((138, 66), (960, 500), (820, 206)):
        frame(name, 10600, 0.7, w, h)
    print(name, "PASS")
