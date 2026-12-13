"""Desktop settings, safe pack installation, and thumbnail loading."""

import json, os, subprocess, tempfile, tomllib, urllib.request, re
from pathlib import Path
from urllib.parse import urlsplit, unquote
from gi.repository import GLib, GdkPixbuf

ROOT = Path(__file__).resolve().parents[2]
DAEMON = ROOT / "target/debug/halod"
CONFIG = Path(GLib.get_user_config_dir()) / "halo/preferences.json"
PACKS = Path(GLib.get_user_data_dir()) / "halo/packs"


def preferences():
    try:
        value = json.loads(CONFIG.read_text())
        return value if isinstance(value, dict) else {}
    except (ValueError, OSError):
        return {}


def save(config):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, mode="w", delete=False) as f:
        json.dump(config, f)
    os.replace(f.name, CONFIG)


def read_pack(directory):
    data = tomllib.loads((directory / "pack.toml").read_text())
    if not re.fullmatch("[a-z0-9-]{1,64}", data["id"]):
        raise ValueError("Invalid pack name")
    for section, key, lo, hi in [
        ("lyrics", "active_scale", 0.75, 1.5),
        ("lyrics", "dim_opacity", 0, 1),
        ("glow", "core", 0, 1),
        ("glow", "halo", 0, 1),
        ("glow", "thickness", 0.01, 0.08),
    ]:
        if not lo <= data[section][key] <= hi:
            raise ValueError(f"Unsupported {key}")
    if not data["glow"]["edges"] or not isinstance(data["name"], str):
        raise ValueError("Missing edges or name")
    return data


def packs():
    result = {}
    for base in (ROOT / "packs", PACKS):
        for manifest in sorted(base.glob("*/pack.toml")):
            try:
                item = read_pack(manifest.parent)
                if manifest.parent.name == item["id"]:
                    result.setdefault(item["id"], item)
            except (ValueError, TypeError, OSError, KeyError):
                continue
    return result


def install(path):
    if not path.is_file() or path.stat().st_size > 6 * 1024**2:
        raise ValueError("Select a pack under 6 MiB")
    PACKS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PACKS) as tmp:
        dest = Path(tmp) / "new"
        proc = subprocess.run(
            [DAEMON, "unpack", path, dest], capture_output=True, text=True, timeout=8
        )
        if proc.returncode:
            raise ValueError(proc.stderr[:250])
        name = read_pack(dest)["id"]
        if name in packs():
            raise ValueError("This pack is already installed.")
        dest.rename(PACKS / name)
        return name


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def thumbnail(url, online):
    uri = urlsplit(url)
    if uri.scheme == "file" and not uri.netloc:
        path = Path(unquote(uri.path))
        if not path.is_file():
            return
        source = path.open("rb")
    elif (
        online
        and uri.scheme == "https"
        and uri.hostname
        in {
            "i.scdn.co",
            "i.ytimg.com",
            "lh3.googleusercontent.com",
            "is1-ssl.mzstatic.com",
        }
    ):
        source = urllib.request.build_opener(NoRedirect).open(url, timeout=3)
    else:
        return
    with source:
        raw = source.read(5242881)
    if len(raw) > 5242880 or not raw.startswith(
        (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")
    ):
        return
    loader = GdkPixbuf.PixbufLoader.new_with_type(
        "png" if raw.startswith(b"\x89") else "jpeg"
    )
    loader.set_size(768, 768)
    loader.write(raw)
    loader.close()
    return loader.get_pixbuf()
