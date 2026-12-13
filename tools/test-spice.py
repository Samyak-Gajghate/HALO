"""Opt-in real CLI integration test. Only a disposable local client copy is changed."""

import sys, shutil, tempfile
from pathlib import Path

sys.path.insert(0, "apps/lyrics-app")
from spice import Client, Selection, digest, Unavailable
from halo import PlayerTools
from integrations import theme_zip

live = Client()
assert live.kind != "Snap"
original = digest(live.active)
saved = (live.folder / "config-xpui.ini").read_bytes()
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    root = tmp / "copy"
    config = tmp / "config"
    config.mkdir()
    apps = root / "Apps"
    apps.mkdir(parents=True)
    for file in live.source().glob("*.spa"):
        shutil.copyfile(file, apps / file.name)
    for snap in live.root.glob("v8_context_snapshot*.bin"):
        shutil.copyfile(snap, root / snap.name)
    (apps / "custom.html").write_text("keep me")
    (root / "spotify").touch()
    (tmp / "prefs").write_text('app.last-launched-version="' + live.version + '"\n')
    conf = config / "config-xpui.ini"
    conf.write_text("[Setting]\nspotify_path = /snap/spotify/current\n")
    try:
        Client(config, live.tool).check()
        raise AssertionError("Snap accepted")
    except Unavailable as error:
        assert "Snap" in str(error)
    conf.write_text(f"[Setting]\nspotify_path = {root}\nprefs_path = {tmp}/prefs\n")
    if "marketplace" in live.apps:
        shutil.copytree(live.apps["marketplace"], config / "CustomApps/marketplace")
    client = Client(config, live.tool)
    assert client.root == root
    baseline = digest(apps)
    theme = theme_zip()
    chosen = Selection(
        "Halo",
        "Nautilus",
        ("bookmark.js", "halo-tide.js"),
        tuple(n for n in ("marketplace", "lyrics-plus") if n in client.apps),
    )
    print("Testing", chosen, flush=True)
    print(client.prepare(chosen, theme, True), flush=True)
    assert (apps / "custom.html").read_text() == "keep me"
    assert "--spice-button: #8dfffa" in (apps / "xpui/colors.css").read_text()
    assert (apps / "xpui/extensions/halo-tide.js").read_bytes() == Path(
        "apps/lyrics-app/halo-tide.js"
    ).read_bytes()
    assert digest(client.original) == baseline
    assert client.profile()["scheme"] == "Nautilus"
    print(
        "PASS: real CLI build with theme, extension, apps and recoverable original",
        flush=True,
    )
    print(client.prepare(Selection("Halo", "Afterdrive"), theme, True), flush=True)
    assert digest(client.original) == baseline
    assert "--spice-button: #ff97dd" in (apps / "xpui/colors.css").read_text()
    marker = apps / "new-version"
    marker.touch()
    try:
        client.restore()
        raise AssertionError("changed client replaced")
    except Unavailable:
        pass
    marker.unlink()
    print(client.restore(), flush=True)
    assert digest(apps) == baseline and not client.original.exists()
    assert original == digest(live.active)
    assert saved == (live.folder / "config-xpui.ini").read_bytes()
    print(
        "PASS: Snap refusal, reapply, drift protection, exact restoration, installed client unchanged"
    )
