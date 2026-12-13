"""Render all illustrative layouts with known word timestamps, no player required."""

import cairo, sys, os
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, "apps/lyrics-app")
import kinetic
from hashlib import sha256

lines = []
for i, s in enumerate(
    [
        "Neon on the water",
        "We ride the last light home",
        "The city folds its windows",
        "And gives the stars away",
    ]
):
    words = [
        dict(
            text=v + (" " if j + 1 < len(s.split()) else ""),
            start_ms=i * 4000 + j * 600,
            end_ms=i * 4000 + (j + 1) * 600,
        )
        for j, v in enumerate(s.split())
    ]
    lines.append(dict(text=s, start_ms=i * 4000, words=words))
view = SimpleNamespace(
    lines=lines, index=2, position=9.5, color="#99ffe4", motion=lambda: True, config={}
)
sheet = cairo.ImageSurface(cairo.FORMAT_RGB24, 1460, 1764)
output = cairo.Context(sheet)
for i, name in enumerate(kinetic.KINETIC):
    hashes = []
    for time in (8.1, 9.65):
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, 720, 240)
        c = cairo.Context(s)
        c.set_source_rgb(0.067, 0.077, 0.139)
        c.paint()
        view.position = time
        view.layout = name
        kinetic.render(view, c, 720, 240)
        hashes.append(sha256(s.get_data()).hexdigest())
    assert hashes[0] != hashes[1], name
    output.set_source_surface(s, i % 2 * 730, i // 2 * 252)
    output.rectangle(i % 2 * 730, i // 2 * 252, 720, 240)
    output.fill()
    print("PASS", name)
if os.getenv("HALO_KINETIC_SHEET"):
    sheet.write_to_png(os.environ["HALO_KINETIC_SHEET"])
