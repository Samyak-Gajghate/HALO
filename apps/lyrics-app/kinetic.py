"""Lyric illustrations drawn from the current track's time anchors, using Pango for text shaping."""

from math import pi, tau, sin, cos, exp
from bisect import bisect_right
import gi, cairo

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
from motion import dot, halo, ink, stroke

KINETIC = (
    "Drift",
    "Lens",
    "Symbols",
    "Prism Lens",
    "Terminal",
    "Glyph Code",
    "Branches",
    "Web",
    "Star chart",
    "Ledger",
    "Bay walk",
    "Alerts",
    "Firefly",
)
ICONS = {
    word: symbol
    for symbol, words in [
        ("☾", "moon night evening dark midnight"),
        ("☀", "sun day morning light bright neon"),
        ("★", "stars star shine sky"),
        ("♥", "you your love heart mine kiss"),
        ("♫", "song sing music dance sound hear"),
        ("⌂", "home city town house"),
        ("≈", "ocean river water sea bay waves"),
        ("ϟ", "thunder lightning storm"),
        ("◷", "time hour minute second clock"),
        ("✈", "away fly flying air"),
        ("↗", "go run walk ride train railway line"),
        ("◇", "glass windows diamond shadow"),
        ("☁", "cloud clouds rain"),
        ("∞", "forever always together"),
        ("✿", "flowers flower bloom"),
    ]
    for word in words.split()
}


def card(c, x, y, w, h, r, color, alpha):
    c.new_sub_path()
    for a, u, v in [
        (-1, x + w - r, y + r),
        (0, x + w - r, y + h - r),
        (1, x + r, y + h - r),
        (2, x + r, y + r),
    ]:
        c.arc(u, v, r, a * pi / 2, (a + 1) * pi / 2)
    c.close_path()
    ink(c, color, alpha)
    c.fill()


def render(view, cr, w, h):
    if not view.lines or w < 8 or h < 8:
        return
    if view.index is None or view.index < 0:
        return
    style = view.layout if view.layout in KINETIC else "Firefly"
    idx = max(0, min(len(view.lines) - 1, view.index or 0))
    line = view.lines[idx]
    time = view.position
    if getattr(view, "anchor", None) and view.anchor[3] and view.motion():
        import time as timer

        origin, base, rate, _ = view.anchor
        elapsed = max(0, timer.monotonic() - base)
        time = origin + rate * (elapsed if view.demo else min(1, elapsed))
        if view.demo:
            time %= view.duration / 1000
    words = line["words"] or [{"text": line["text"], "start_ms": line["start_ms"]}]
    at = bisect_right(words, time * 1000, key=lambda word: word["start_ms"]) - 1
    cur = max(0, at)
    active = words[cur]
    clock = time if view.motion() else 0
    progress = max(0, time - active["start_ms"] / 1000)
    settle = exp(-progress * 10) if view.motion() else 0
    color = view.color[1:]
    white = "ffffff"
    muted = "b9c4dc"
    font = view.config.get("face", "Sans")
    factor = view.config.get("text_scale", 100) / 100
    layout = PangoCairo.create_layout(cr)

    def text(x, y, content, size, tint=white, maxw=None, opacity=1, family=None):
        if not content:
            return
        f = Pango.FontDescription()
        f.set_family(family or font)
        f.set_weight(Pango.Weight.BOLD)
        f.set_absolute_size(max(9, min(size * factor, h * 0.33)) * Pango.SCALE)
        layout.set_font_description(f)
        layout.set_text(content, -1)
        layout.set_width(-1)
        tw, th = layout.get_pixel_size()
        scale = min(1, (maxw or w * 0.94) / max(1, tw))
        if scale < 0.55:
            scale = 0.72
            layout.set_width(int((maxw or w * 0.94) * Pango.SCALE / scale))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            tw, th = layout.get_pixel_size()
        cr.save()
        cr.translate(x, y)
        cr.scale(scale, scale)
        cr.move_to(-tw / 2, -th / 2)
        ink(cr, tint, opacity)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    def sung(x, y, size, maxw):
        import html

        f = Pango.FontDescription()
        f.set_family(font)
        f.set_weight(Pango.Weight.BOLD)
        f.set_absolute_size(size * factor * Pango.SCALE)
        layout.set_font_description(f)
        layout.set_width(int(maxw * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_alignment(Pango.Alignment.CENTER)
        layout.set_markup(
            "".join(
                '<span foreground="#{}">{}</span>'.format(
                    "84ffde" if j <= at else muted, html.escape(word["text"])
                )
                for j, word in enumerate(words)
            ),
            -1,
        )
        cr.move_to(x - maxw / 2, y - layout.get_pixel_size()[1] / 2)
        PangoCairo.show_layout(cr, layout)
        layout.set_attributes(None)
        layout.set_alignment(Pango.Alignment.LEFT)

    def token(i):
        word = words[i]["text"].strip()
        icon = ICONS.get(word.lower().strip(".,;!?'’—:"))
        return (
            icon + "  "
            if icon and style in ("Symbols", "Prism Lens", "Glyph Code")
            else ""
        ) + word

    cr.save()
    cr.rectangle(0, 0, w, h)
    cr.clip()
    if style == "Firefly":
        if idx:
            text(
                w * 0.5,
                h * 0.13,
                view.lines[idx - 1]["text"],
                h * 0.078,
                muted,
                w * 0.84,
                0.64,
            )
        if idx + 1 < len(view.lines):
            text(
                w * 0.5,
                h * 0.87,
                view.lines[idx + 1]["text"],
                h * 0.078,
                muted,
                w * 0.84,
                0.77,
            )
        firefly(view, cr, w, h, time, words, cur, at, font, factor, color)
    elif style in ("Lens", "Symbols", "Prism Lens"):
        lens = style != "Symbols"
        for j in range(-1, 2):
            i = cur + j
            if not 0 <= i < len(words):
                continue
            u = j + settle * 0.78
            power = exp(-u * u * 2.8)
            size = h * (0.129 + (0.195 if lens else 0.103) * power)
            text(
                w / 2,
                h * (0.5 + 0.32 * u),
                token(i),
                size,
                color if i == at else muted,
                opacity=0.53 + 0.47 * power,
            )
    elif style == "Drift":
        for i in range(max(0, cur - 3), cur + 1):
            age = cur - i + settle
            scale = 1 / (1 + 0.23 * age)
            x = w * (
                0.5
                + sin(clock * 0.74 + i * 1.67) * 0.31 * (1 - scale)
                + 0.085 * cos(clock * 0.52)
            )
            y = h * (0.813 - age * 0.284 * scale**0.45)
            cr.save()
            cr.translate(x, y)
            cr.rotate(0.084 * sin(clock * 0.55 + i * 0.32))
            cr.transform(cairo.Matrix(1, 0.06 * cos(clock * 0.6), -0.16, 1, 0, 0))
            text(
                0,
                0,
                token(i),
                h * 0.212 * scale,
                color if i == at else white,
                w * 0.6,
                scale**2,
            )
            cr.restore()
    elif style in ("Terminal", "Glyph Code"):
        card(cr, 10, 6, w - 20, h - 12, 17, "070c19", 0.86)
        for i, tint in enumerate(["ff667b", "ffd076", "68dd97"]):
            ink(cr, tint)
            dot(cr, 31 + 16 * i, 24, 4.3)
        text(
            w / 2,
            25,
            "TRACK   /   " + str(idx + 1).zfill(3),
            11,
            muted,
            family="Monospace",
        )
        prefix = " ".join(token(j) for j in range(max(0, cur - 6), cur))
        token_now = token(cur)
        if view.motion() and at >= 0:
            span = max(0.06, (active.get("end_ms", 0) - active["start_ms"]) / 1000)
            token_now = token_now[
                : int(1 + len(token_now) * min(1, progress / min(0.6, span)))
            ]
        text(w / 2, h * 0.43, prefix, 20, muted, w * 0.84, family="Monospace")
        text(w / 2, h * 0.68, "> " + token_now, 32, color, w * 0.82, family="Monospace")
        ink(cr, "ff657d", 0.8 + 0.15 * cos(clock * 5))
        cr.rectangle(w - 40, h * 0.59, 6, h * 0.18)
        cr.fill()
    elif style in ("Branches", "Web", "Star chart"):
        total = len(words)
        start = max(0, min(cur - 4, total - 9))
        n = min(9, total)
        coords = []
        for i in range(n):
            f = (i + 0.5) / n
            if style == "Web":
                a = f * tau - 0.5 * pi + sin(clock * 0.45) * 0.12
                x = w * (0.5 + 0.396 * cos(a))
                y = h * (0.49 + 0.346 * sin(a))
            elif style == "Star chart":
                x = w * f
                y = h * (0.42 + 0.18 * sin(17 * f + idx) + 0.035 * sin(clock + i))
            else:
                x = w * f
                y = h * (0.38 + 0.118 * (-1) ** i + 0.06 * sin(6 * f + clock * 0.6))
            coords.append((x, y))
        if style == "Web":
            for i, (x, y) in enumerate(coords):
                cr.move_to(w * 0.5, h * 0.5)
                cr.line_to(x, y)
                ink(cr, color, 0.58 if i + start <= at else 0.19)
                stroke(cr, 1.2)
            for radius in (0.34, 0.71, 1):
                for x, y in coords:
                    cr.line_to(
                        w * 0.5 + (x - w * 0.5) * radius,
                        h * 0.5 + (y - h * 0.5) * radius,
                    )
                cr.close_path()
                ink(cr, muted, 0.28)
                stroke(cr, 0.9)
            text(w / 2, h / 2, token(cur), 24, color, w * 0.27)
        for i, (x, y) in enumerate(coords):
            j = i + start
            if i and style != "Web":
                u, v = coords[i - 1]
                cr.move_to(u, v)
                if style == "Branches":
                    cr.curve_to((x + u) / 2, v, (x + u) / 2, y, x, y)
                else:
                    cr.line_to(x, y)
                ink(cr, color, 0.75 if j <= at else 0.24)
                stroke(cr, 1.65)
            if j == at:
                halo(cr, x, y, 43, 43, color, 0.6)
            ink(cr, color if j <= at else muted)
            dot(cr, x, y, 6 if j == at else 3)
            if style == "Star chart":
                cr.move_to(x - 9, y)
                cr.line_to(x + 9, y)
                cr.move_to(x, y - 9)
                cr.line_to(x, y + 9)
                stroke(cr, 1)
            text(
                x,
                y + (21 if y < h * 0.5 else -21),
                token(j),
                18,
                color if j == at else white,
                w * 0.89 / n,
            )
        if style != "Web":
            text(w / 2, h * 0.848, line["text"], 20, white)
    elif style == "Bay walk":
        card(cr, 4, 3, w - 8, h - 6, 16, "15343c", 0.98)
        # A stylised San Francisco street grid and moving route.
        cr.save()
        cr.rectangle(12, 9, w - 24, h - 18)
        cr.clip()
        cr.translate(w / 2, h / 2)
        cr.rotate(-0.22)
        for i in range(-26, 27):
            x = i * 31 - (idx % 6 + 1 - settle) * 14
            cr.move_to(x, -h)
            cr.line_to(x, h)
            cr.move_to(-w, i * 20)
            cr.line_to(w, i * 20)
            ink(cr, "719094", 0.32)
            stroke(cr, 2.4 if i % 5 == 0 else 0.86)
        cr.restore()
        text(w * 0.2, h * 0.18, "NORTH BEACH", 11, muted)
        text(w * 0.77, h * 0.54, "EMBARCADERO", 11, muted)
        for j in range(-5, 2):
            x = w * (0.5 + (j + settle) * 0.12)
            y = h * (0.41 + 0.125 * sin(idx + j))
            cr.line_to(x, y)
        ink(cr, "64e6fa")
        stroke(cr, 3)
        y = h * (0.41 + 0.125 * sin(idx))
        ink(cr, "ff7064")
        dot(cr, w * 0.5, y - 13, 12)
        ink(cr, white)
        dot(cr, w * 0.5, y - 13, 5)
        card(cr, w * 0.12, h * 0.64, w * 0.76, h * 0.29, 18, "101b26", 0.96)
        sung(w / 2, h * 0.78, 23, w * 0.7)
    else:
        for j in [-2, -1, 0]:
            if idx + j < 0:
                continue
            y = h * (0.815 + j * 0.316 + settle * 0.05)
            ledger = style == "Ledger"
            card(
                cr,
                w * 0.085,
                y - h * 0.139,
                w * 0.83,
                h * 0.278,
                14,
                "15352d" if ledger else "2c324a",
                1 + 0.18 * j,
            )
            text(
                w * 0.16,
                y,
                "↗" if ledger else "♫",
                22,
                "8affc8" if ledger else "a1b9ff",
            )
            if j == 0:
                sung(w * 0.48, y, 19, w * 0.53)
            else:
                text(
                    w * 0.48,
                    y,
                    view.lines[idx + j]["text"],
                    19,
                    white,
                    w * 0.53,
                    1 + 0.18 * j,
                )
            stamp = view.lines[idx + j]["start_ms"] // 1000
            text(
                w * 0.824,
                y,
                f"+ {idx + j + 1}.00" if ledger else f"{stamp // 60}:{stamp % 60:02}",
                14,
                "83ffcc" if ledger else muted,
                w * 0.136,
            )
    cr.restore()


def firefly(view, c, w, h, time, words, cur, at, font, factor, tint):
    """Follow the glyph positions of the shaped line, keeping ligatures intact."""
    from motion import gradient

    line = "".join(word["text"] for word in words)
    if not line.strip():
        return
    layout = PangoCairo.create_layout(c)
    desc = Pango.FontDescription()
    desc.set_family(font)
    desc.set_weight(Pango.Weight.BOLD)
    desc.set_absolute_size(min(h * 0.22 * factor, w * 0.085) * Pango.SCALE)
    layout.set_font_description(desc)
    layout.set_text(line, -1)
    width, height = layout.get_pixel_size()
    scale = min(1, w * 0.92 / max(1, width))
    if scale < 0.49:
        # A moving window around the current phrase keeps long verses readable.
        first = max(0, cur - 2)
        last = min(len(words), cur + 3)
        if last - first < len(words):
            return firefly(
                view,
                c,
                w,
                h,
                time,
                words[first:last],
                cur - first,
                at - first,
                font,
                factor,
                tint,
            )
    c.save()
    c.translate((w - width * scale) / 2, (h - height * scale) / 2)
    c.scale(scale, scale)
    active = words[cur]
    start = active["start_ms"]
    duration = max(1, active.get("end_ms", start + 1) - start)
    progress = (
        max(0, min(1, (time * 1000 - start) / duration))
        if view.motion()
        else float(at >= 0)
    )
    offset = sum(len(word["text"].encode()) for word in words[:cur])
    rect = layout.index_to_pos(offset)
    rtl = rect.width < 0
    final = layout.index_to_pos(offset + len(active["text"].rstrip().encode()))
    x0 = rect.x / Pango.SCALE
    x1 = final.x / Pango.SCALE
    if cur == len(words) - 1:
        x1 = 0 if rtl else width
    x = x0 + progress * (x1 - x0)
    pulse = getattr(view, "pulse", 0) if view.motion() else 0
    y = height * (1.03 - 0.15 * sin(pi * progress))
    if view.motion() and at >= 0:
        halo(c, x, height * 0.64, height * 1.8, height * 1.2, tint, 0.18 + 0.12 * pulse)
        for j in range(22):
            u = (j * 0.618 + time * 0.67) % 1
            px = x + (1 if rtl else -1) * height * u * 1.45
            py = y + height * u * (0.32 * sin(7 * j + time * 3) - 0.6 * u)
            ink(c, tint, (1 - u) ** 2 * 0.9)
            dot(c, px, py, 0.6 + 1.2 * (1 - u))
        halo(c, x, y, 18, 13, tint, 0.97)
        ink(c, "ffffff")
        dot(c, x, y, 2.4 + 1.6 * pulse)
    c.move_to(0, 0)
    ink(c, "acb2c9", 0.9)
    PangoCairo.show_layout(c, layout)
    c.rectangle(x if rtl else -4, -5, (width - x if rtl else x) + 4, height + 10)
    c.clip()
    c.move_to(0, 0)
    c.set_source(gradient(x + (1 if rtl else -1) * height * 2, 0, x, 0, tint, "ffffff"))
    PangoCairo.show_layout(c, layout)
    c.restore()


def karaoke(view, c, w, h):
    """Composite a lyric layout over a scene, with a feathered backing for contrast."""
    if view.index is None or view.index < 0 or not view.lines:
        return
    c.save()
    fade = cairo.LinearGradient(0, h * 0.35, 0, h)
    for at, opacity in [(0, 0), (0.45, 0.64), (0.68, 0.91), (1, 0.78)]:
        fade.add_color_stop_rgba(at, 0.015, 0.023, 0.07, opacity)
    c.set_source(fade)
    c.paint()
    c.translate(w * 0.06, h * 0.55)
    render(view, c, w * 0.88, h * 0.405)
    c.restore()
