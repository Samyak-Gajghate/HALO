"""Exercise the manager and cancel confirmation in a private display session."""

import os, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, "apps/lyrics-app")
from halo import Gtk, GLib
from spice_view import Manager
from spice import Client
from PIL import ImageGrab


def spin(seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.003)


with tempfile.TemporaryDirectory() as tmp:
    c = Client()
    app = Gtk.Application()
    app.register()
    window = Gtk.ApplicationWindow(application=app)
    window.library = {"aurora": {"spotify": {"spicetify_theme": "Default"}}}
    window.pack = "aurora"
    window.scene = "Nautilus"
    window.pixels = b"sample"
    window.accent = "#456789"
    m = Manager(window, c)
    m.present()
    spin(0.4)
    assert m.selection().scheme == "Nautilus"
    assert len(m.palettes) == 11
    assert m.palettes["Album"][0] != "94f4cf"
    assert "halo-tide.js" in m.checks["Extensions"]
    m.scheme.set_selected(2)
    assert m.selection().scheme == "Singularity"
    if os.getenv("HALO_MANAGER_CAPTURE"):
        ImageGrab.grab().save(os.environ["HALO_MANAGER_CAPTURE"])
    m.ask("apply")
    spin(0.3)
    dialog = next(
        w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.MessageDialog)
    )
    assert "Spotify" in dialog.get_property("secondary-text")
    dialog.response(Gtk.ResponseType.CANCEL)
    assert not m.busy
    m.destroy()
    window.destroy()
    print("PASS: all eleven Halo schemes, selection, disclosure and cancellation")
