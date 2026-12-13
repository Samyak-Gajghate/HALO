"""Procedural Halo scenes. Coordinates are centred horizontally, height = 360."""

from math import sin, cos, pi, tau, exp
from random import Random
from functools import lru_cache
import cairo

THEMES = {
    "Eventide": ("#ffda98", "#512b40", "#291932"),
    "Nautilus": ("#8dfffa", "#083650", "#0f1841"),
    "Singularity": ("#ffd5ae", "#462339", "#271831"),
    "Kintsugi": ("#ffbcca", "#49293f", "#361d30"),
    "Phase Silk": ("#c1acff", "#30265a", "#162851"),
    "Afterdrive": ("#ff97dd", "#472161", "#141c49"),
}


@lru_cache(None)
def rgb(s):
    return tuple(int(s[i : i + 2], 16) / 255 for i in (0, 2, 4))


rng = Random(417)
seeds = [tuple(rng.random() for _ in range(6)) for i in range(360)]


def ink(c, s, a=1):
    c.set_source_rgba(*rgb(s), a)


def gradient(x0, y0, x1, y1, *stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for i, s in enumerate(stops):
        g.add_color_stop_rgb(i / (len(stops) - 1), *rgb(s))
    return g


def sky(c, *stops):
    c.set_source(gradient(0, 0, 0, 360, *stops))
    c.paint()


def dot(c, x, y, r):
    c.new_sub_path()
    c.arc(x, y, r, 0, tau)
    c.fill()


def halo(c, x, y, w, h, color, alpha):
    c.save()
    c.translate(x, y)
    c.scale(w, h)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
    for f, a in ((0, 1), (0.34, 0.48), (1, 0)):
        g.add_color_stop_rgba(f, *rgb(color), alpha * a)
    c.set_source(g)
    c.rectangle(-1, -1, 2, 2)
    c.fill()
    c.restore()


def stroke(c, width=1):
    c.set_line_width(width)
    c.stroke()


def stars(c, w, t, count=120):
    for a, b, d, e, f, g in seeds[:count]:
        x = (a - 0.5) * w
        y = b * 360
        ink(c, "ebf4ff", 0.26 + 0.19 * sin(t * (0.6 + d) + e * 20) + 0.42 * g)
        dot(c, x, y, 0.25 + d**5 * 1.2)
        if d > 0.966:
            c.move_to(x - 4, y)
            c.line_to(x + 4, y)
            c.move_to(x, y - 5)
            c.line_to(x, y + 5)
            stroke(c, 0.55)


def eventide(c, w, t, b):
    sky(c, "482853", "dc5659", "ffab61", "833453", "25152e")
    x = w * 0.105
    halo(c, x, 160, 375, 215, "ff9b3e", 0.85)
    stars(c, w, t, 60)
    c.set_source(gradient(0, 58, 0, 218, "fff9d1", "ffda7c", "ff8542"))
    dot(c, x, 151, 89 + b[0] * 5)
    # High cirrus; strokes converge towards the sun.
    for u, v, q, s, m, n in seeds[:38]:
        p = (u * w + t * (4 + q * 3)) % (w + 200) - w * 0.5 - 100
        y = 45 + v * 153
        ink(c, "ffdbad", 0.1 + 0.24 * s)
        c.move_to(p, y)
        c.rel_line_to(q * 80 + 16, 0)
        stroke(c, 0.5 + 2 * m)
    # Atmospheric perspective and wind ripples along the lee slopes.
    for i, (top, base) in enumerate(
        [
            ("e77052", "bb4b50"),
            ("c24a49", "8c3048"),
            ("a02e49", "561f42"),
            ("622042", "341536"),
            ("341331", "1b1028"),
        ]
    ):

        def ridge(px):
            u = px * (0.009 + 0.0007 * i) + i * 2.47 - t * (0.065 + 0.058 * i)
            return (
                203
                + i * 31
                + sin(u) * 23
                + sin(2 * u + 0.4) * 9
                + cos(u * 0.44) * 15
                + sin(u * 3 + t * 0.4) * b[2] * 4
            )

        pts = [(px, ridge(px)) for px in range(-int(w / 2) - 6, int(w / 2) + 9, 5)]
        for px, y in pts:
            c.line_to(px, y)
        c.line_to(w * 0.51, 370)
        c.line_to(-w * 0.51, 370)
        c.close_path()
        c.set_source(gradient(0, 185 + 31 * i, 0, 261 + 31 * i, top, base))
        c.fill()
        for k in range(6):
            for px, y in pts:
                c.line_to(px, y + 1 + k * (1.5 + 0.005 * (px - x) ** 2 / (w * 0.08)))
            ink(c, "ffbd77", 0.48 if not k else 0.09)
            stroke(c, 0.9)
    for i in range(7):
        px = ((t * 19 + i * 24) % (w + 230)) - w * 0.5 - 65
        y = 126 + sin(t * 0.65 + i) * 6 + abs(i - 3) * 10
        a = sin(t * 4.7 + i * 0.7) * 5
        ink(c, "38182b")
        c.move_to(px - 9, y - a)
        c.rel_curve_to(6, 0, 8, a, 9, a)
        c.rel_curve_to(3, -a, 7, -a, 10, -a)
        stroke(c, 1.6)


def nautilus(c, w, t, b):
    sky(c, "084463", "062342", "071430", "090e25")
    for j in range(12):
        x = w * (j / 10 - 0.55) + 40 * cos(t * 0.32 + j)
        c.move_to(x, 0)
        c.line_to(x + 18 + j % 5 * 9, 0)
        c.line_to(x - 90, 290)
        c.line_to(x - 183, 290)
        g = cairo.LinearGradient(0, 0, 0, 290)
        g.add_color_stop_rgba(0, 0.39, 0.93, 1, 0.074)
        g.add_color_stop_rgba(1, 0.2, 0.76, 1, 0)
        c.set_source(g)
        c.fill()
    for u, v, q, s, m, n in seeds[:115]:
        x = (u - 0.5) * w + 7 * sin(2 * t + v * 100)
        y = (v * 360 - t * (5 + q * 18)) % 360
        ink(c, "8ffbf7", 0.12 + 0.37 * s)
        dot(c, x, y, 0.33 + 1.45 * q**4)
    for i, (px, y0, k, col) in enumerate(
        [
            (-0.39, 169, 0.39, "62c9fb"),
            (0.363, 96, 0.44, "a19dff"),
            (-0.235, 85, 0.62, "7af7ff"),
            (0.23, 183, 0.56, "fd9ddd"),
            (0, 118, 1.16, "69fff4"),
        ]
    ):
        p = t * (1.8 + 0.1 * i) + i * 3
        x = w * px + 17 * sin(t * 0.44 + 3 * i)
        y = y0 + 16 * cos(0.8 * t + i) + 7 * sin(p)
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        c.rotate(0.14 * sin(0.5 * t + 2 * i))
        r = 55 + 6 * cos(p) + 8 * b[i]
        halo(c, 0, -8, 139, 130, col, 0.29)
        for j in range(17):
            u = j / 8 - 1
            length = 100 + 56 * cos(j * 2.1) + 26 * (1 - u * u)
            for n in range(25):
                f = n / 24
                c.line_to(
                    u * r * 0.83 * (1 - 0.3 * f)
                    + sin(f * 8 - p + j * 0.33) * f * (14 + b[5] * 14)
                    + sin(f * 5 - t) * f * 14,
                    length * f + 10,
                )
            ink(c, col, 0.29 + 0.33 * (j % 3 == 0))
            stroke(c, 0.75 if j % 4 else 2)
        h = 62 - 5 * cos(p)
        c.move_to(-r, 10)
        c.curve_to(-r, -h * 1.28, r, -h * 1.28, r, 10)
        for j in range(8):
            c.rel_curve_to(-r / 13, 10, -r / 5.5, 10, -r / 4, 0)
        g = cairo.LinearGradient(0, -h, 0, 20)
        for f, a in ((0, 0.95), (0.28, 0.45), (0.73, 0.13), (1, 0.66)):
            g.add_color_stop_rgba(f, *rgb(col), a)
        c.set_source(g)
        c.fill_preserve()
        ink(c, col, 0.95)
        stroke(c, 1.35)
        for j in range(-5, 6):
            u = j / 5
            c.move_to(0, -h * 0.92)
            c.curve_to(r * u * 0.85, -h * 0.77, r * u, -15, r * u, 9)
            ink(c, col, 0.42)
            stroke(c, 0.86)
            ink(c, "d4ffff", 0.86)
            dot(c, r * u, 11, 1.9)
        halo(c, 0, 0, 34, 22, col, 0.94)
        c.restore()


def singularity(c, w, t, b):
    sky(c, "070812", "201121", "090811")
    stars(c, w, t, 235)
    c.save()
    c.translate(0, 180)
    c.rotate(-0.105 + 0.038 * sin(t * 0.38))
    r = 73 + 6 * b[0]
    halo(c, 0, 0, w * 0.58, 135, "fa5726", 0.46)
    halo(c, 0, 0, 183, 177, "ff8834", 0.48)
    # Far side of the disk bends over the photon ring.
    for side in [-1, 1]:
        if side == 1:
            ink(c, "05040a")
            dot(c, 0, 0, r)
            for thick, alpha in [(16, 0.08), (7, 0.21), (2, 0.95)]:
                ink(c, "ffe3a4", alpha)
                c.arc(0, 0, r + 1, 0, tau)
                stroke(c, thick)
        for j in range(26):
            q = j / 26
            radius = 92 + q**1.4 * w * 0.53
            for n in range(69):
                a = n * pi / 68
                x = radius * cos(a)
                y = sin(a) * (radius * 0.12 + 3 * sin(4 * a - t + j * 0.11))
                bend = exp(-((x / (84 + q * 65)) ** 2))
                y += sin(a) * bend * ((1 - q) * 90 if side < 0 else 16 + 6 * b[2])
                c.line_to(x, side * y)
            ink(
                c,
                "ff994b" if j > 7 else "fff1a6",
                (0.2 + 0.45 * (1 - q)) * (0.7 + 0.26 * cos(j * 1.4 + t)),
            )
            stroke(c, 1 + (1 - q) * 2)
    for a, d, q, s, m, n in seeds[:160]:
        r1 = 106 + q * w * 0.51
        angle = (a * tau - t * (0.25 + 1.5 * (1 - q) ** 3)) % tau
        if angle > pi:
            continue
        for i in range(9):
            u = min(pi, angle + i * 0.024 * d)
            x = r1 * cos(u)
            y = sin(u) * (0.12 * r1 + 8 * s) + sin(u) * exp(
                -((x / (84 + q * 65)) ** 2)
            ) * (16 + 6 * b[2])
            c.line_to(x, y)
        ink(c, "ffdb88", 0.25 + 0.6 * m)
        stroke(c, 0.65 + 1.7 * n)
    halo(c, 0, 22, w * 0.44, 20, "ff9944", 0.56)
    c.restore()


def silk(c, w, t, b):
    sky(c, "120d2c", "0a1226", "171330")
    halo(c, -0.17 * w, 163, w * 0.42, 170, "4f37de", 0.52)
    halo(c, 0.25 * w, 180, w * 0.36, 172, "157bbb", 0.45)
    stars(c, w, t, 68)
    # A pair of folded sheets defined by travelling waves and a rotating cross section.
    for layer in range(2):
        g = gradient(
            -w / 2,
            0,
            w / 2,
            0,
            *(
                ("5c38bb", "ec75f9", "ffcab3", "9968ff", "6448d7")
                if layer
                else ("147aca", "74ffff", "6087ff", "8bffdf", "1185ba")
            ),
        )
        samples = []
        for j in range(97):
            u = j / 96
            a = u * 7.4 + t * 0.93 + layer * 2.3
            f = sin(u * pi) ** 0.55
            mid = 180 + f * (sin(a) * 59 + cos(2 * a - t * 0.42) * 24)
            twist = cos(u * 13 - t * 1.43 + layer)
            amp = (48 + 24 * b[1 + layer * 4]) * f
            samples.append(
                (w * (u - 0.5), mid, twist * amp, amp * sin(a * 1.6 - t) * 0.55)
            )
        c.push_group_with_content(cairo.CONTENT_ALPHA)
        c.set_source_rgba(1, 1, 1, 0.76 if layer else 0.59)
        for k in range(30):
            v = k / 14.5 - 1
            for x, mid, s, h in samples:
                c.line_to(x, mid + v * s + (1 - v * v) * h)
            stroke(c, 1.4 if k % 7 == 0 else 0.64)
        mask = c.pop_group()
        c.set_source(g)
        c.mask(mask)
        for j in range(15):
            x, mid, s, h = samples[int((j * 6.3 + t * (11 + layer * 5)) % 96)]
            v = sin(j * 22)
            ink(c, "ffffff", 0.9)
            dot(c, x, mid + v * s + (1 - v * v) * h, 1.55)


def kintsugi(c, w, t, b):
    sky(c, "291a36", "84415a", "e78e89", "4b203d")
    x = w * 0.115
    halo(c, x, 159, 240, 180, "ffae85", 0.62)
    ink(c, "ffe6c9")
    dot(c, x, 154, 88)
    for i in range(4):
        for j in range(141):
            u = j / 140
            y = (
                227
                + i * 34
                + 33 * sin(12 * u + 3 * i)
                + 13 * sin(37 * u + i)
                + 4 * sin(u * 73 + i)
            )
            c.line_to((u - 0.5) * w, y)
        c.line_to(w / 2, 370)
        c.line_to(-w / 2, 370)
        ink(c, ["a85767", "773c59", "4a2b47", "261931"][i])
        c.fill()

    def branch(x, y, a, length, depth, seed=1):
        angle = a + (0.034 + 0.013 * b[4]) * sin(t * 1.2 + length + depth) * (6 - depth)
        dx, dy = cos(angle) * length, sin(angle) * length
        c.move_to(x, y)
        c.rel_curve_to(dx * 0.4, dy * 0.15, dx * 0.69, dy * 0.85, dx, dy)
        ink(c, "201429")
        stroke(c, 0.64 * depth**2 + 0.7)
        x += dx
        y += dy
        if depth > 0:
            branch(x, y, angle - 0.44, length * 0.72, depth - 1, seed * 2)
            branch(x, y, angle + 0.63, length * 0.61, depth - 1, seed * 2 + 1)
        if depth < 3:
            for j in range(5):
                u, v, q, s, m, n = seeds[(j + seed * 19) % 300]
                ink(c, ["ffb6bc", "f8879d", "ffdbcb"][j % 3], 0.96)
                dot(c, x + 24 * u - 12, y + 18 * v - 9, 2 + q * 3)

    branch(-w * 0.52, 104, 0.04, min(158, w * 0.17), 5)
    c.save()
    c.scale(-1, 1)
    branch(-w * 0.53, 4, 0.35, min(112, w * 0.13), 4)
    c.restore()
    for u, v, q, s, m, n in seeds[:82]:
        x = (
            ((u * w + t * (18 + 28 * q) + (19 + 8 * b[6]) * sin(t + v * 33)) % (w + 14))
            - w / 2
            - 7
        )
        y = ((v * 395 + t * (13 + 21 * m) + 14 * cos(t + q * 12)) % 395) - 16
        c.save()
        c.translate(x, y)
        c.rotate(t * (1 + q) + m * 19)
        c.scale(0.32 + q * 0.93, 0.17 + 0.62 * abs(sin(t * 1.7 + s * 8)))
        ink(c, "ffd9c7" if q > 0.55 else "ff97ad", 0.87)
        c.move_to(-6, 0)
        c.curve_to(-2, -4, 5, -5, 7, 0)
        c.curve_to(2, 5, -4, 4, -6, 0)
        c.fill()
        c.restore()


def afterdrive(c, w, t, b):
    sky(c, "150d37", "60208e", "fe5085", "1b0e37")
    stars(c, w, t, 110)
    halo(c, 0, 142, 241, 155, "ff5e58", 0.85)
    c.save()
    c.arc(0, 137, 98, 0, tau)
    c.clip()
    c.set_source(gradient(0, 37, 0, 225, "ffe59a", "ff7c55", "f42e86"))
    c.rectangle(-106, 32, 212, 83)
    c.fill()
    for j in range(11):
        c.rectangle(-106, 118 + 11 * j, 212, 10 - j * 0.69)
        c.fill()
    c.restore()
    for i in range(2):
        for j in range(68):
            u, v, q, s, m, n = seeds[70 * i + j]
            x = (j / 68 - 0.5) * w
            ht = (
                14 + (40 + 86 * v) * min(1, abs(x) / (w * 0.35)) ** 1.3 + 12 * b[j % 10]
            )
            y = 229 - ht + 18 * i
            wid = 6 + w / 68
            ink(c, "482054" if not i else "1a1137")
            c.rectangle(x, y, wid, 230 - y)
            c.fill()
            ink(c, "fb7eb5", 0.7)
            c.rectangle(x, y, wid, 1.4)
            c.fill()
            if i:
                for k in range(int((228 - y) / 8)):
                    if sin(k * j * 35) > 0.12:
                        ink(c, "70b9ff" if m > 0.5 else "ff678b", 0.66)
                        c.rectangle(x + 3, y + 4 + k * 8, wid * 0.38, 2)
                        c.fill()
    c.set_source(gradient(0, 224, 0, 360, "511358", "1c123d", "0b0b26"))
    c.rectangle(-w / 2, 224, w, 136)
    c.fill()
    for j in range(-18, 19):
        c.move_to(j * w * 0.009, 224)
        c.line_to(j * w * 0.12, 360)
    for j in range(16):
        f = (j / 16 + t * 0.21) % 1
        y = 224 + 136 * f**3
        c.move_to(-w / 2, y)
        c.line_to(w / 2, y)
    ink(c, "b548e7", 0.62)
    stroke(c, 1.1)
    for side in [-1, 1]:
        for j in range(8):
            f = (j * 0.125 + t * 0.55) % 1
            for k in range(8):
                d = max(0, f - k * 0.012)
                c.line_to(side * (0.06 + 0.29 * d * d) * w, 224 + 136 * d**2)
            ink(c, "ff76bf" if side < 0 else "52e8ff", 0.9)
            stroke(c, 1 + 3 * f)
    halo(c, 0, 224, w * 0.48, 14, "ff549d", 0.85)


SCENES = dict(
    zip(
        THEMES,
        (eventide, nautilus, singularity, kintsugi, silk, afterdrive),
        strict=True,
    )
)


def draw(c, width, height, scene, time, bands, pulse=0.0):
    if not width or not height:
        return
    c.save()
    scale = height / 360
    c.translate(width / 2, 0)
    c.scale(scale, scale)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_MITER)
    c.set_antialias(cairo.ANTIALIAS_FAST)
    span = width / scale
    # A short impulse changes each scene's geometry independently of steady levels.
    bands = [
        min(1.45, x + pulse * w)
        for x, w in zip(bands, (0.8, 0.6, 0.4, 0.3, 0.55, 0.48, 0.64, 0.31, 0.25, 0.2))
    ]
    SCENES[scene](c, span, time, bands)
    if pulse > 0.025:
        origin = {
            "Eventide": (0.105, 151, 92),
            "Singularity": (0, 180, 77),
            "Kintsugi": (0.115, 154, 89),
            "Nautilus": (0, 118 + 16 * cos(0.8 * time) + 7 * sin(time * 1.8), 68),
        }
        if scene in origin:
            x, y, r = origin[scene]
            c.save()
            c.translate(x * span, y)
            if scene == "Singularity":
                c.rotate(-0.105)
                c.scale(2.55, 0.32)
            if scene == "Nautilus":
                c.translate(17 * sin(0.44 * time), -12)
                c.scale(1.25, 0.84)
            ink(c, THEMES[scene][0][1:], 0.52 * pulse)
            c.arc(0, 0, r + (1 - min(pulse, 1)) * 47, 0, tau)
            stroke(c, 1.2 + pulse)
            c.restore()
        elif scene == "Afterdrive":
            f = (1 - min(1, pulse)) ** 3
            halo(c, 0, 224 + 136 * f, span * 0.55, 5 + 14 * f, "ff97dd", 0.86 * pulse)
        elif scene == "Phase Silk":
            for side in (-1, 1):
                x = side * (1 - min(pulse, 1)) * span * 0.45
                halo(c, x, 180, span * 0.16, 125, "bf97ff", 0.34 * pulse)
    c.restore()


def demo_bands(t):
    return [(0.15 + 0.85 * abs(sin(3 * t + i * 0.64))) ** 4 for i in range(10)]
