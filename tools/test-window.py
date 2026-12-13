"""Run with xvfb-run -a dbus-run-session -- /usr/bin/python3 tools/test-window.py"""

import os
import sys
import tempfile
import subprocess
import time
from pathlib import Path

sys.path.insert(0, "apps/lyrics-app")
from halo import Window, Gtk, GLib, Gio


def until(condition):
    deadline = time.monotonic() + 8
    while not condition():
        GLib.MainContext.default().iteration(False)
        time.sleep(0.005)
        assert time.monotonic() < deadline, "Window did not reach expected state"


with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(
        HALO_OFFLINE="1",
        XDG_CACHE_HOME=tmp,
        XDG_CONFIG_HOME=tmp,
        XDG_DATA_HOME=tmp,
        PATH=tmp + ":" + os.environ["PATH"],
    )
    # Substitute a synthetic output source. Never access a real sound device.
    monitor = Path(tmp) / "parec"
    monitor.write_text("""#!/usr/bin/python3
import sys,time
assert '--device=@DEFAULT_MONITOR@' in sys.argv
while True:
    sys.stdout.buffer.write(bytes([0,32,0,224])*1024)
    sys.stdout.buffer.flush()
    time.sleep(.04)
""")
    monitor.chmod(0o700)
    import desktop

    desktop.PACKS = Path(tmp) / "halo/packs"
    desktop.CONFIG = Path(tmp) / "config.json"
    script = Path(tmp) / "player"
    script.write_text(
        "position 1500000\nplay\nsleep 1800\npause\nposition 4000000\nsleep 10000"
    )
    app = Gtk.Application(application_id="org.example.Halo1.Window")
    app.register()
    window = Window(app)
    window.present()
    player = subprocess.Popen(["target/debug/halo-fake-player", script])
    try:
        until(lambda: window.song.get_text() == "Halo demo")
        window.sound.popup()
        until(
            lambda: window.volume.get_sensitive() and window.volume.get_value() == 100
        )
        window.volume.set_value(50)
        until(lambda: window.volume_note.get_text() == "Volume is read-only")
        window.sound.popdown()
        lyrics = Path("crates/halo-lyrics/tests/fixtures/basic.lrc").read_text()
        window.call("ImportLyrics", GLib.Variant("(ss)", (window.key, lyrics)))
        until(lambda: window.rows[1].get_text() == "First line")
        until(
            lambda: (
                window.rows[1].get_text() == "Second line"
                and "Paused" in window.status.get_text()
            )
        )
        window.change("excluded", ["halo_fake"])
        until(lambda: not window.key)
        window.change("excluded", [])
        until(lambda: window.song.get_text() == "Halo demo")
        print("PASS: player exclusion and re-selection")
        xml = Path("crates/halo-lyrics/tests/fixtures/voices.ttml").read_text()
        window.call("ImportLyrics", GLib.Variant("(ss)", (window.key, xml)))
        until(lambda: window.rows[1].get_text() == "Over the sea")
        window.config.update(translation=True, romanization=True)
        window.set_layout("Duet")
        assert window.rows[1].get_halign() == Gtk.Align.END
        window.index = 0
        window.show_annotation()
        assert window.annotation.get_text() == "lait and air\nLumière et air"
        window.set_layout("Firefly")
        assert window.kinetic.get_visible()
        window.set_layout("Stage")
        window.call("ImportLyrics", GLib.Variant("(ss)", (window.key, lyrics)))
        until(lambda: window.rows[1].get_text() == "Second line")
        print(
            "PASS: TTML, duet, pronunciation, translation, Firefly and LRC replacement"
        )
        player.terminate()
        player.wait()
        until(lambda: not window.key)
        player = subprocess.Popen(["target/debug/halo-fake-player", script])
        until(lambda: window.rows[1].get_text() == "First line")
        window.call("PresenterReady", None)
        until(lambda: window.presenter)
        window.change("glow", True)
        until(lambda: window.bar.get_opacity() < 0.99)
        until(lambda: window.signal_time > 0)
        window.change("manual_color", True)
        assert len(window.light_options()["colors"]) == 2
        for mode in ["Idle", "Flow", "Still"]:
            window.change("light_mode", mode)
            assert not window.audio_active()
            window.ambient()
            assert window.light_level > 0
            until(lambda: bool(window.sources))
        window.change("light_mode", "Music")
        window.change("glow", False)
        assert not window.sources and not window.frame_timer
        window.change("global", 50)
        window.change(window.track_pref(), -50)
        window.call(
            "ImportLyrics",
            GLib.Variant("(ss)", (window.key, "[00:01]<00:01>Light <00:03>up<00:05>")),
        )
        until(lambda: window.rows[1].get_text() == "Light up")
        assert "Word sync" in window.badge.get_text()
        pack = desktop.install(Path("site/prism.halopack"))
        window.library = desktop.packs()
        window.change("pack", pack)
        assert desktop.preferences()["pack"] == "prism"
        pix = desktop.GdkPixbuf.Pixbuf.new(
            desktop.GdkPixbuf.Colorspace.RGB, False, 8, 32, 32
        )
        pix.fill(0xFF0077FF)
        cover = Path(tmp) / "cover.png"
        pix.savev(str(cover), "png", [], [])
        window.art_url = cover.as_uri()
        window.load_art(window.art_url, False)
        until(lambda: window.cover is not None)
        assert len(window.pixels) == 3072
        window.search()
        controls = window.transcript.get_child().get_first_child().get_next_sibling()
        controls.get_first_child().set_active(True)
        result = window.transcript.get_child().get_last_child().get_child()
        if isinstance(result, Gtk.Viewport):
            result = result.get_child()
        result.get_first_child().emit("clicked")
        assert window.transcript is None
        window.search()
        controls = window.transcript.get_child().get_first_child().get_next_sibling()
        controls.get_last_child().emit("clicked")
        assert window.transcript is None
        window.time_lyrics()
        editor = window.editor
        editor.entry.get_buffer().set_text("Open sky\nCome home")
        editor.advance()
        assert len(editor.draft.units) == 6
        if os.getenv("HALO_TIMING_SCREENSHOT"):
            from PIL import ImageGrab

            for moment in (0.12, 0.74, 1.21, 1.91):
                editor.draft.tap(round(moment * 1000))
            editor.render()
            for _ in range(70):
                GLib.MainContext.default().iteration(False)
                time.sleep(0.006)
            ImageGrab.grab(bbox=(0, 0, editor.get_width(), editor.get_height())).save(
                os.environ["HALO_TIMING_SCREENSHOT"]
            )
            editor.draft.times.clear()
            editor.render()
        for t in (1, 2, 3, 4, 5, 6):
            window.anchor = (t, time.monotonic(), 1, True)
            editor.advance()
        assert editor.save.get_visible()
        import cairo

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 570, 100)
        editor.timeline(editor.strip, cairo.Context(surface), 570, 100)
        assert len(set(bytes(surface.get_data()))) > 8
        editor.pop()
        assert not editor.save.get_visible()
        window.anchor = (6, time.monotonic(), 1, True)
        editor.advance()
        editor.advance()
        assert editor.confirm
        editor.advance()
        until(lambda: window.lines and window.lines[0]["text"] == "Open sky")
        assert window.lines[1]["words"][1]["text"] == "home"
        assert abs(window.lines[0]["words"][1]["start_ms"] - 2000) < 30
        print(
            "PASS: align, follow player, tap editor, undo and enhanced LRC round trip"
        )
        window.call("ForgetLyrics", GLib.Variant("(s)", (window.key,)))
        until(lambda: not window.lines)
        window.toggle_demo()
        window.command("PlayPause")
        window.seek(8.5)
        window.jump(15)
        assert abs(window.position - 23.5) < 0.1
        window.jump(-15)
        print("PASS: volume read, read-only fallback and 15-second jumps")
        assert window.rows[1].get_text() == "The city folds its windows"
        conn = window.proxy.get_connection()
        window._caption_target = conn.get_unique_name()
        received = []
        sub = conn.signal_subscribe(
            None,
            "org.example.Halo1.Window",
            "Caption",
            "/org/example/Halo1/Window",
            None,
            0,
            lambda *args: received.append(args[5].unpack()),
        )
        window.desktop_line("private")
        window.config["captions"] = True
        window.desktop_line("Hello <world>")
        window.config["captions"] = False
        window.desktop_line()
        until(lambda: len(received) >= 2)
        assert received == [("Hello <world>", 0), ("", 0)]
        conn.signal_unsubscribe(sub)
        print("PASS: private caption delivery, opt-in and clearing")
        window.search()
        assert window.transcript is not None
        window.transcript.close()
        from typography import STYLES

        remote = Gio.DBusActionGroup.get(
            app.get_dbus_connection(),
            app.get_application_id(),
            "/org/example/Halo1/Window",
        )
        until(lambda: remote.has_action("lyric-layout"))
        remote.activate_action("lyric-layout", GLib.Variant("s", "Symbols"))
        until(lambda: window.layout == "Symbols")
        window.pin()
        until(lambda: "Symbols" in remote.get_action_state("lyric-layout").unpack())
        window.pin()
        remote.activate_action("listening", GLib.Variant("s", "Styles"))
        print("PASS: remote layout selection and pinned menu state")
        until(lambda: window.audition.pop.get_visible())
        audition = window.audition
        current = window.layout
        audition.select("Firefly")
        audition.step(-1)
        assert audition.name == "Alerts"
        audition.step(1)
        audition.pin()
        assert "Firefly" in window.config["pinned"]
        audition.pin()
        for choice in [1, 2, 3, 0]:
            audition.source.set_selected(choice)
            audition.update()
            assert audition.view.lines
        assert current == window.layout
        if os.getenv("HALO_TEST_SCREENSHOT"):
            from PIL import ImageGrab

            for _ in range(65):
                GLib.MainContext.default().iteration(False)
                time.sleep(0.006)
            ImageGrab.grab().save(os.environ["HALO_TEST_SCREENSHOT"] + ".chooser.png")
        window.mode_button.popdown()
        print("PASS: audition sources, arrows and pin without changing playback")
        for style in STYLES:
            window.set_layout(style)
            assert window.layout == style
            assert "city" in window.rows[1].get_text() or style == "Typewriter"
        window.pin()
        assert window.layout in window.config["pinned"]
        window.pin()
        window.set_layout("Star chart")
        until(lambda: window.kinetic.get_visible())
        window.set_layout("Messages")
        window.open_mini()
        until(lambda: window.mini.get_visible())
        assert "city" in window.mini_line.get_text()
        window.mini.close()
        until(lambda: window.get_visible())
        print("PASS: layouts, mini player, manual gradient and ambient modes")
        window.select_scene("Iris")
        assert window.color == "#e4baff"
        window.jump_line(1)
        assert window.position == 12.0
        window.mark_loop()
        window.seek(17)
        window.mark_loop()
        assert window.position == 12.0
        window.mark_loop()
        assert window.end_point is None
        assert not window.note.get_visible()
        import motion

        window.scene_menu.popup()
        until(lambda: window.scene_menu.get_popover().get_visible())
        for name in motion.THEMES:
            window.select_scene(name)
            assert window.scene == name
        window.select_scene("Nautilus")
        window.toggle_cinema()
        assert window.expanded and not window.rows[1].get_visible()
        window.toggle_cinema()
        assert window.rows[1].get_visible()
        window.change("comfort", True)
        assert not window.motion()
        window.change("comfort", False)
        assert window.motion()
        window.set_layout("Firefly")
        window.toggle_karaoke()
        assert window.karaoke and window.expanded and not window.rows[1].get_visible()
        window.seek(14.25)
        window.command("PlayPause")
        until(lambda: window.visual_time > 2.1)
        if os.getenv("HALO_TEST_SCREENSHOT"):
            from PIL import ImageGrab

            for _ in range(75):
                GLib.MainContext.default().iteration(False)
                time.sleep(0.005)
            ImageGrab.grab(bbox=(0, 0, window.get_width(), window.get_height())).save(
                os.environ["HALO_TEST_SCREENSHOT"]
            )
        window.command("PlayPause")
        frozen = window.visual_time
        for _ in range(20):
            GLib.MainContext.default().iteration(False)
            time.sleep(0.006)
        assert window.visual_time == frozen and frozen > 2
        window.toggle_karaoke()
        assert not window.expanded and window.kinetic.get_visible()
        window.toggle_demo()
        print("PASS: motion gallery, cinema, pause and reduced motion")
        assert window.song.get_text() == "Halo demo"
        print("PASS: silent demo, search, scene switching, jump to lyric")
        print("PASS: spectrum, offsets, word sync, styles, artwork")
        print("PASS: playback, LRC import, paused seek, disconnect, cache reload")
    finally:
        player.terminate()
        player.wait()
        window.stop()
