"""Live lyric auditions. No playback or preference changes until the user chooses."""

from bisect import bisect_right
from types import SimpleNamespace
import time
from gi.repository import Gtk, Gdk, GLib, Pango
from kinetic import render, KINETIC
from stage import button, DEMO


def score(phrases, length):
    lines = []
    for i, phrase in enumerate(phrases):
        tokens = phrase.split()
        stride = length * 0.92 / len(tokens)
        words = [
            dict(
                text=t + (" " if j + 1 < len(tokens) else ""),
                start_ms=i * length + j * stride,
                end_ms=i * length + (j + 1) * stride,
            )
            for j, t in enumerate(tokens)
        ]
        lines.append(dict(text=phrase, words=words, start_ms=i * length))
    return lines, length * len(lines)


SAMPLES = [
    score(DEMO, 3200),
    score(
        [
            "Follow the glow",
            "Where the river runs",
            "Moon on the water",
            "Two hearts as one",
        ],
        4200,
    ),
    score(
        [
            "Race into the night",
            "Lightning in my shoes",
            "Stars on the highway",
            "Can't slow down",
        ],
        2000,
    ),
]


class Audition:
    def __init__(self, owner, pop, styles, tiles):
        self.owner = owner
        self.pop = pop
        self.styles = styles
        self.name = owner.layout
        self.start = time.monotonic()
        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pop.set_child(shell)
        self.source = Gtk.DropDown.new_from_strings(
            ["Last Light", "River Moon", "Night Drive", "Current lyrics"]
        )
        self.source.connect("notify::selected", self.restart)
        top = Gtk.Box(spacing=6)
        self.title = Gtk.Label(hexpand=True, xalign=0)
        self.title.add_css_class("badge")
        top.append(self.title)
        top.append(self.source)
        shell.append(top)
        self.stack = Gtk.Stack(height_request=150)
        self.stack.add_css_class("audition")
        shell.append(self.stack)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_draw_func(self.paint)
        self.stack.add_named(self.canvas, "motion")
        rows = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=5, valign=Gtk.Align.CENTER
        )
        self.rows = []
        for i in range(3):
            label = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=30)
            label.add_css_class("sample" if i == 1 else "time")
            rows.append(label)
            self.rows.append(label)
        self.stack.add_named(rows, "type")
        self.css = Gtk.CssProvider()
        self.rows[1].get_style_context().add_provider(self.css, 800)
        actions = Gtk.Box(spacing=6)
        actions.append(
            button("go-previous-symbolic", "Previous layout", lambda *_: self.step(-1))
        )
        self.use = Gtk.Button(label="Use layout", hexpand=True)
        self.use.add_css_class("primary")
        self.use.connect("clicked", lambda *_: owner.set_layout(self.name))
        actions.append(self.use)
        self.star = button("starred-symbolic", "Pin preview", self.pin)
        actions.append(self.star)
        actions.append(
            button("go-next-symbolic", "Next layout", lambda *_: self.step(1))
        )
        shell.append(actions)
        tiles.set_min_content_height(186)
        shell.append(tiles)
        pop.connect("show", self.open)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.keys)
        pop.add_controller(keys)
        self.view = None

    def keys(self, controller, key, *_):
        if key in (Gdk.KEY_Left, Gdk.KEY_Right):
            self.step(1 if key == Gdk.KEY_Right else -1)
            return True
        return False

    def open(self, *_):
        self.start = time.monotonic()
        self.select(self.owner.layout)

    def pin(self, *_):
        self.owner.toggle_pin(self.name)
        self.update_star()

    def update_star(self):
        pinned = self.name in self.owner.config.get("pinned", [])
        self.star.set_icon_name(
            "starred-symbolic" if pinned else "non-starred-symbolic"
        )
        self.star.set_tooltip_text("Unpin preview" if pinned else "Pin preview")

    def restart(self, *_):
        self.start = time.monotonic()
        self.update()

    def step(self, delta):
        names = list(self.styles)
        self.select(names[(names.index(self.name) + delta) % len(names)])

    def select(self, name):
        self.name = name
        self.title.set_text(name.upper())
        self.use.set_label("Use " + name)
        self.update_star()
        self.stack.set_visible_child_name("motion" if name in KINETIC else "type")
        css = self.styles[name].replace("@tint", self.owner.color)
        self.css.load_from_data(
            (
                ".sample{font-weight:bold;font-size:21px;color:white;" + css + "}"
            ).encode()
        )
        self.update()

    def update(self):
        if not self.pop.get_visible():
            return
        owner = self.owner
        choice = self.source.get_selected()
        if choice < len(SAMPLES):
            lines, length = SAMPLES[choice]
            pos = (time.monotonic() - self.start) * 1000 % length
            index = bisect_right(lines, pos, key=lambda l: l["start_ms"]) - 1
        elif owner.lines and not owner.config.get("hide"):
            lines = owner.lines
            pos = owner.position * 1000
            index = max(0, owner.index or 0)
        else:
            self.stack.set_visible_child_name("type")
            for i, label in enumerate(self.rows):
                label.set_text("No lyrics available" if i == 1 else "")
            return
        self.stack.set_visible_child_name("motion" if self.name in KINETIC else "type")
        if self.name in KINETIC:
            self.view = SimpleNamespace(
                lines=lines,
                index=index,
                position=pos / 1000,
                layout=self.name,
                config=owner.config,
                color=owner.color,
                motion=owner.motion,
                pulse=owner.pulse,
            )
            self.canvas.queue_draw()
            return
        for i, label in enumerate(self.rows):
            j = index + i - 1
            text = lines[j]["text"] if 0 <= j < len(lines) else ""
            if i == 1 and self.name == "Typewriter" and owner.motion():
                text = (
                    "".join(
                        word["text"]
                        for word in lines[j]["words"]
                        if word["start_ms"] <= pos
                    )
                    or text
                )
            label.set_text(text)
            label.set_visible(
                i == 1 or self.name not in ("Solo", "Subtitles", "Spotlight")
            )
            label.set_halign(
                (Gtk.Align.START if j % 2 == 0 else Gtk.Align.END)
                if self.name in ("Duet", "Messages")
                else Gtk.Align.CENTER
            )

    def paint(self, _, cr, w, h):
        if self.view:
            render(self.view, cr, w, h)
