"""Render the six scenes against an original synthesized track. Run at the project root."""

import array
import cairo
import json
import random
import sys
import subprocess
import tempfile
import wave
from pathlib import Path
from math import sin, tau, exp, tanh

sys.path.insert(0, "apps/lyrics-app")
import motion
from rims import EdgeMotion, paint_frame

if "--lyrics" in sys.argv:
    import kinetic
    from types import SimpleNamespace

    lines = []
    for i, phrase in enumerate(
        [
            "Neon on the water",
            "A train across the bay",
            "The city folds its windows",
            "And gives the stars away",
            "I hear a little thunder",
            "Beneath the railway line",
        ]
    ):
        parts = phrase.split()
        starts = [[0, 1000, 1500, 2000], [0, 500, 1500, 2000, 2500]][len(parts) - 4]
        words = [
            dict(
                text=word + (" " if j < len(parts) - 1 else ""),
                start_ms=4000 * i + starts[j],
                end_ms=4000 * i + (starts + [3750])[j + 1],
            )
            for j, word in enumerate(parts)
        ]
        lines.append(dict(text=phrase, start_ms=i * 4000, words=words))
    view = SimpleNamespace(lines=lines, config={}, motion=lambda: True)


rate = 48000
demo_audio = "--demo-audio" in sys.argv
length = 32 if demo_audio else 24
rng = random.Random(8729)
samples = array.array("d", [0.0]) * rate * length


def note(start, duration, midi, amp, voice):
    freq = 440 * 2 ** ((midi - 69) / 12)
    offset = round(start * rate)
    for j in range(min(int(rate * duration), len(samples) - offset)):
        t = j / rate
        phase = t * tau * freq
        if voice == "kick":
            val = sin(tau * (50 * t + 2.7 * (1 - exp(-39 * t)))) * exp(-12 * t)
        elif voice == "hat":
            val = rng.uniform(-1, 1) * exp(-68 * t)
        elif voice == "clap":
            val = (0.64 * rng.uniform(-1, 1) + 0.36 * sin(phase)) * exp(-19 * t)
        elif voice == "pluck":
            val = (
                sin(phase + 0.75 * sin(phase * 2) * exp(-7 * t)) + 0.15 * sin(phase * 3)
            ) * exp(-6 * t)
        elif voice == "pad":
            val = (
                (sin(phase) + sin(phase * 1.004))
                * 0.5
                * min(1, t * 3, (duration - t) * 3)
            )
        else:
            val = (sin(phase) + 0.19 * sin(2 * phase)) * exp(-3 * t)
        samples[offset + j] += val * amp * min(1, j / 64, (duration - t) * 80)


for bar, root in enumerate([38, 34, 41, 36] * (length // 8)):
    base = bar * 2
    chord = [root + 12, root + (15 if root == 38 else 16), root + 19, root + 26]
    for n in chord:
        note(base, 2.45, n, 0.065, "pad")
    for beat in range(4):
        at = base + beat * 0.5
        note(at, 0.36, 0, 0.94, "kick")
        note(at + 0.076, 0.38, root + (-12 if root > 39 else 0), 0.33, "bass")
        note(at + 0.25, 0.11, 0, 0.103, "hat")
        if beat % 2:
            note(at, 0.24, 55, 0.23, "clap")
    for idx in range(8):
        if idx in (0, 5) and bar < 4:
            continue
        midi = chord[[0, 2, 3, 1, 2, 3, 2, 1][idx]] + 12
        start = base + idx * 0.25
        note(start, 0.7, midi, 0.148, "pluck")
        note(start + 0.375, 0.5, midi, 0.047, "pluck")

pcm = array.array(
    "h",
    (
        int(tanh(v) * 29400 * min(1, (len(samples) - i) / 24000))
        for i, v in enumerate(samples)
    ),
)
if demo_audio:
    with wave.open(sys.argv[1], "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "NONE"))
        out.writeframes(pcm.tobytes())
    sys.exit(0)

response = subprocess.run(
    ["target/debug/examples/preview"],
    input=pcm.tobytes(),
    stdout=subprocess.PIPE,
    check=True,
)
data = [json.loads(line) for line in response.stdout.splitlines()]
print("attacks", sum(x[2] for x in data), "BPM", max(x[4] for x in data), flush=True)
fps = 30
w, h = 960, 540
with tempfile.TemporaryDirectory() as temp:
    sound = Path(temp) / "audio.wav"
    with wave.open(str(sound), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "NONE"))
        f.writeframes(pcm.tobytes())
    video = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr0",
            "-s",
            "960x540",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            sound,
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-crf",
            "16",
            "-preset",
            "fast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            sys.argv[1],
        ],
        stdin=subprocess.PIPE,
    )
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(s)
    envelope = [0.0] * 10
    visual = 2.0
    edges = EdgeMotion()
    serial = sample = 0
    for frame in range(fps * length):
        seconds = frame / fps
        bands, level, attack, pulse, bpm = data[
            min(len(data) - 1, int(seconds * rate / 1024))
        ]
        for i, value in enumerate(bands):
            target = min(1, value**0.5 * 3)
            envelope[i] += (target - envelope[i]) * (
                1 - exp(-(13 if target > envelope[i] else 4.2) / fps)
            )
        visual += (0.56 + 1.45 * pulse) * (bpm / 120 if bpm else 1) / fps
        name = list(motion.THEMES)[frame // (4 * fps)]
        motion.draw(c, w, h, name, visual, envelope, pulse)
        if "--lyrics" in sys.argv:
            view.index = int(seconds // 4)
            view.layout = [
                "Firefly",
                "Lens",
                "Branches",
                "Star chart",
                "Web",
                "Firefly",
            ][view.index]
            view.color = motion.THEMES[name][0]
            view.position = seconds
            view.pulse = pulse
            kinetic.karaoke(view, c, w, h)
        if "--rims" in sys.argv:
            while sample < len(data) and sample <= int(seconds * rate / 1024):
                serial += int(data[sample][2])
                sample += 1
            pattern = ["Prism", "Silk", "Orbit", "Echo", "Silk", "Prism"][
                frame // (4 * fps)
            ]
            palette = [
                motion.THEMES[name][0],
                ["#ff7a82", "#d887ff", "#ff847e", "#fff7c0", "#89faff", "#65fffc"][
                    frame // (4 * fps)
                ],
            ]
            settings = {
                "pattern": pattern,
                "enabled": True,
                "colors": palette,
                "gain": 1,
                "core": 0.85,
                "halo": 0.66,
            }
            sources = edges.step(seconds, settings, bands, level, pulse, bpm, serial)
            paint_frame(c, w, h, 0.08, sources)
        c.save()
        c.select_font_face(
            "DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD
        )
        c.set_font_size(14)
        label = "H A L O    /    " + " ".join(name.upper())
        if "--lyrics" in sys.argv:
            label += "   /   " + view.layout.upper()
        if "--rims" in sys.argv:
            label += "   /   " + pattern.upper()
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_source_rgba(0.02, 0.02, 0.07, 0.65)
        c.set_line_width(38)
        c.move_to(42, 42)
        c.line_to(56 + c.text_extents(label)[2], 42)
        c.stroke()
        c.set_source_rgb(1, 1, 1)
        c.move_to(41, 47)
        c.show_text(label)
        c.restore()
        video.stdin.write(s.get_data())
    video.stdin.close()
    assert video.wait() == 0
