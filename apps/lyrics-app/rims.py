"""One clock and one set of light sources for all desktop presenters.
Each source has a side, position, radius, depth, RGB and opacity. Positions
advance clockwise from the upper left, in fractions of the edge length.
"""

from math import exp, sin, cos, tau, sqrt
import cairo

PATTERNS = ("Prism", "Orbit", "Echo", "Silk", "Classic")
SIDES = ("top", "right", "bottom", "left")
FRAME_SIG = "(a(iddddddd))"


def clamp(x):
    return max(0.0, min(1.0, x))


def tint(s):
    return tuple(int(s[i : i + 2], 16) / 255 for i in (1, 3, 5))


class EdgeMotion:
    def __init__(self):
        self.values = [0.0] * 10
        self.level = self.phase = self.pulse = 0.0
        self.echoes = []
        self.serial = None
        self.last = None
        self.last_echo = -1.0

    def step(self, now, options, bands, level, pulse, bpm, serial):
        dt = min(0.15, max(0, now - self.last)) if self.last is not None else 0.04
        self.last = now
        mode = options.get("mode", "Music")
        music = mode == "Music"
        quiet = options.get("comfort") or mode == "Still"
        if not options.get("enabled"):
            self.level = 0
            self.echoes.clear()
            return []

        def smooth(old, target):
            tau = 0.06 if target > old else 0.40
            return old + (target - old) * (1 - exp(-dt / tau))

        target = clamp(level) if music else 0.65
        self.level = smooth(self.level, target) if music else target
        if self.level < 0.008:
            self.echoes.clear()
            self.serial = serial
            return []
        strength = min(1.5, max(0, options.get("impact", 1)))
        self.pulse = smooth(
            self.pulse, clamp(pulse * strength) if music and target else 0.0
        )
        if not quiet:
            speed = (
                (max(0.55, min(1.7, bpm / 120)) if bpm else 1)
                if music
                else (0.24 if mode == "Idle" else 0.82)
            )
            self.phase += dt * speed * (1 + 0.85 * self.pulse)
        t = self.phase if not quiet else 0.0
        if music:
            for j in range(10):
                self.values[j] = smooth(
                    self.values[j], clamp(sqrt(clamp(bands[j])) * 3)
                )
        else:
            self.values = [0.45 + 0.32 * sin(1.7 * t + j * 0.7) for j in range(10)]
        hit = self.serial != serial if music else int(t * 0.9) != self.serial
        self.serial = serial if music else int(t * 0.9)
        if hit and now - self.last_echo > 0.34 and not quiet:
            self.last_echo = now
            self.echoes.append(t)
        self.echoes = [birth for birth in self.echoes if t - birth < 1.8][-4:]
        pattern = options.get("pattern", "Prism")
        if quiet:
            pattern = "Classic"
        a, b = map(tint, options.get("colors", ["#6df5ff", "#ff87c9"]))
        if options.get("solid"):
            b = a
        gain = clamp(options.get("gain", 0.7))
        intensity = (
            0.29
            if quiet
            else (
                0.25 + 0.6 * self.level + 0.18 * self.pulse
                if music
                else 0.62 + 0.11 * sin(t * 1.9)
            )
        )
        if music:
            intensity *= min(1, self.level * 4)
        intensity = clamp(intensity) * gain
        lights = []
        allowed = options.get("edges", SIDES)

        def source(side, x, r, d, mix, weight):
            side %= 4
            alpha = clamp(weight * intensity)
            if alpha < 0.001 or SIDES[side] not in allowed:
                return
            mix = clamp(mix)
            color = [p + (q - p) * mix for p, q in zip(a, b)]
            lights.append((side, x, r, d, *color, alpha))

        def travel(p, r, d, mix, weight):
            p %= 4
            edge = int(p)
            x = p - edge
            source(edge, x, r, d, mix, weight)
            if x < r:
                source(edge - 1, x + 1, r, d, mix, weight)
            if x + r > 1:
                source(edge + 1, x - 1, r, d, mix, weight)

        core = clamp(options.get("core", 0.6))
        halo = clamp(options.get("halo", 0.4))
        power = self.pulse if not quiet else 0
        for i in range(4):
            mix = 0.5 - 0.45 * cos(i * tau / 4 + t * 0.64)
            # Negative radius denotes an edge-wide, feathered wash.
            source(i, 0.5, -1, 1, mix, halo * (1 if pattern == "Classic" else 0.46))
            source(i, 0.5, -1, 0.09, mix, core * (1 if pattern == "Classic" else 0.7))
        if pattern == "Prism":
            # Low notes spread across the bottom. Upper harmonics light the top.
            for edge, idxs in enumerate(
                ((7, 8, 9), (5, 6, 7), (0, 1, 2, 3), (3, 4, 5))
            ):
                for j, k in enumerate(idxs):
                    v = self.values[k]
                    x = (j + 0.5 + 0.15 * sin(t * 1.9 + k)) / len(idxs)
                    source(
                        edge,
                        x,
                        0.39,
                        0.25 + 0.7 * v,
                        k / 9,
                        (0.09 + v * 0.86) * halo * 2,
                    )
                    source(edge, x, 0.22, 0.09 + 0.09 * v, k / 9, core * v)
        elif pattern == "Orbit":
            for k in range(2):
                for j in range(9):
                    u = j / 9
                    travel(
                        t * 0.62 + 2 * k - u * 0.65,
                        0.10 + 0.06 * u,
                        0.88 - 0.54 * u,
                        k + (1 - 2 * k) * u * 0.65,
                        (1 - u) ** 2 * halo * 1.55,
                    )
                travel(t * 0.62 + 2 * k, 0.045, 0.14, k, core)
        elif pattern == "Echo":
            for birth in self.echoes:
                u = (t - birth) / 1.8
                for direction in (-1, 1):
                    x = 2.5 + direction * 2 * (1 - (1 - u) ** 1.5)
                    travel(
                        x,
                        0.24 + 0.18 * u,
                        0.98 - 0.48 * u,
                        u,
                        halo * 2 * (1 - u) ** 0.7,
                    )
                    travel(x, 0.11, 0.17, u, core * (1 - u))
            source(2, 0.5, 0.54, 0.28 + 0.72 * power, 0.25, halo * (0.36 + power))
        elif pattern == "Silk":
            for i in range(4):
                for j in range(9):
                    x = (j + 0.5) / 9
                    angle = (i + x) * tau
                    wave = (
                        0.5
                        + 0.26 * sin(2 * angle + 2 * t)
                        + 0.23 * cos(3 * angle - t * 1.6)
                    )
                    mix = 0.5 + 0.5 * cos(angle + t)
                    v = self.values[(i * 3 + j // 3) % 10]
                    source(
                        i,
                        x,
                        0.225,
                        0.12 + 0.65 * wave + 0.22 * v,
                        mix,
                        halo * (0.42 + 0.72 * v),
                    )
        return lights


def paint_edge(c, length, width, lights, side):
    for i, x, r, d, red, green, blue, alpha in lights:
        if i != side:
            continue
        depth = max(1, d * width)
        if r < 0:
            g = cairo.LinearGradient(0, 0, 0, depth)
            for stop, f in ((0, 1), (0.22, 0.56), (0.7, 0.08), (1, 0)):
                g.add_color_stop_rgba(stop, red, green, blue, alpha * f)
            c.set_source(g)
            c.rectangle(0, 0, length, depth)
            c.fill()
        else:
            c.save()
            c.translate(x * length, 0)
            c.scale(r * length, depth)
            g = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
            for stop, f in ((0, 1), (0.34, 0.56), (0.74, 0.09), (1, 0)):
                g.add_color_stop_rgba(stop, red, green, blue, alpha * f)
            c.set_source(g)
            c.rectangle(-1, 0, 2, 1)
            c.fill()
            c.restore()


def paint_frame(c, w, h, thickness, lights):
    if not lights or min(w, h) < 1:
        return
    size = min(w, h) * min(0.08, max(0.01, thickness))
    for i, (x, y, length) in enumerate(((0, 0, w), (w, 0, h), (w, h, w), (0, h, h))):
        c.save()
        c.translate(x, y)
        c.rotate(i * tau / 4)
        c.rectangle(0, 0, length, size)
        c.clip()
        paint_edge(c, length, size, lights, i)
        c.restore()


def packet(lights):
    """Fixed-size GVariant tuples have four bytes of padding after the integer."""
    from gi.repository import GLib
    from struct import Struct

    record = Struct("=i4x7d")
    data = b"".join(record.pack(*source) for source in lights)
    return GLib.Variant.new_from_bytes(
        GLib.VariantType.new(FRAME_SIG), GLib.Bytes.new(data), False
    )
