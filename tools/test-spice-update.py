from pathlib import Path
import sys, tempfile, shutil, os

sys.path.insert(0, "apps/lyrics-app")
from halo import Gtk
from integrations import theme_zip
from spice import Client, Selection, digest, Unavailable
from unittest.mock import patch

with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    root = tmp / "client"
    active = root / "Apps"
    active.mkdir(parents=True)
    for name in ("xpui.spa", "login.spa"):
        (active / name).write_text("original")
    (root / "spotify").touch()
    (tmp / "prefs").write_text('app.last-launched-version="1.3.4"')
    (tmp / "config-xpui.ini").write_text(
        f"[Setting]\nspotify_path={root}\nprefs_path={tmp}/prefs\n"
    )
    cli = tmp / "spicetify"
    cli.write_text("""#!/usr/bin/python3
import sys,os,configparser,json,shutil
from pathlib import Path
config=Path(os.environ["SPICETIFY_CONFIG"])
if "-c" in sys.argv:
    print(config/"config-xpui.ini")
    sys.exit()
s=configparser.ConfigParser()
s.read(config/"config-xpui.ini")
o=s["Setting"]
target=Path(o["spotify_path"])/"Apps/xpui"
target.mkdir()
(target/"index.html").touch()
(target/"spicetify-config.json").write_text(json.dumps(dict(theme_name=o["current_theme"],scheme_name=o["color_scheme"])))
shutil.copyfile(config/"Themes/Halo/user.css",target/"user.css")
""")
    cli.chmod(0o700)
    c = Client(tmp, cli)
    original = digest(active)
    pick = Selection("Halo", "Kintsugi")
    z = theme_zip()
    with patch("spice.closed", lambda: None):
        c.prepare(pick, z)
        assert digest(active) == original and not c.original.exists()
        with patch.object(Path, "replace", side_effect=OSError("simulated failure")):
            try:
                c.prepare(pick, z, True)
            except OSError:
                pass
            else:
                raise AssertionError()
        assert digest(active) == original and not c.original.exists()
        c.prepare(pick, z, True)
        (tmp / "prefs").write_text('app.last-launched-version="1.3.5"')
        (active / "xpui.spa").write_text("new release")
        version2 = digest(active)
        c = Client(tmp, cli)
        try:
            c.restore()
        except Unavailable:
            pass
        else:
            raise AssertionError()
        c.prepare(pick, z, True)
        assert digest(next(root.glob(".halo-previous-*")) / "Apps") == original
        assert digest(c.original) == version2
        c.restore()
        assert digest(active) == version2
        print(
            "PASS: test-build isolation, forced commit failure rollback, version change refusal, archive, updated restore"
        )
