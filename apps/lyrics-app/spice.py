"""Spicetify builds are isolated. Installing an approved build is a separate action."""

import configparser
import ctypes
from dataclasses import dataclass
import hashlib
import fcntl
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile


class Unavailable(ValueError):
    pass


def ini(path):
    result = configparser.ConfigParser(interpolation=None, strict=False)
    result.read(path, encoding="utf-8-sig")
    return result


def digest(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise Unavailable("Expected a real application directory.")
    out = hashlib.sha256()
    for entry in sorted(folder.rglob("*")):
        if entry.is_symlink() or not (entry.is_file() or entry.is_dir()):
            raise Unavailable("Links and special files are not supported.")
        out.update(str(entry.relative_to(folder)).encode() + b"\0")
        if entry.is_file():
            with entry.open("rb") as f:
                out.update(hashlib.file_digest(f, "sha256").digest())
    return out.hexdigest()


def exchange(first, second):
    """Linux atomic directory exchange, including on restore. Never a delete-then-copy."""
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, "renameat2"):
        raise Unavailable("This system lacks atomic directory exchange.")
    if libc.renameat2(-100, os.fsencode(first), -100, os.fsencode(second), 2):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def closed():
    for name in Path("/proc").glob("[0-9]*/comm"):
        try:
            if name.read_text().strip().lower() == "spotify":
                raise Unavailable(
                    "Quit Spotify completely before applying or restoring."
                )
        except (OSError, UnicodeError):
            continue


@dataclass(frozen=True)
class Selection:
    theme: str
    scheme: str
    extensions: tuple = ()
    apps: tuple = ()


class Client:
    def __init__(self, config=None, cli=None):
        self.folder = Path(
            config
            or Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
            / "spicetify"
        )
        self.tool = Path(
            cli or shutil.which("spicetify") or Path.home() / ".spicetify/spicetify"
        ).resolve()
        data = ini(self.folder / "config-xpui.ini")
        self.settings = {
            k: v for section in data.sections() for k, v in data.items(section)
        }
        root = self.settings.get("spotify_path") or "/usr/share/spotify"
        self.root = Path(root).expanduser().resolve()
        self.active = self.root / "Apps"
        self.original = self.root / ".halo-original"
        self.info = self.root / ".halo-profile.json"
        self.prefs = Path(
            self.settings.get("prefs_path") or self.folder.parent / "spotify/prefs"
        ).expanduser()
        self.kind = (
            "Snap"
            if "/snap/" in root
            or "/snap/" in str(self.root)
            or (not self.active.exists() and Path("/snap/bin/spotify").exists())
            else "Flatpak"
            if "flatpak" in str(self.root).lower()
            else "Debian"
            if self.root == Path("/usr/share/spotify")
            else "Desktop"
        )
        self.version = self.get_version()
        self.themes = self.files("Themes", "color.ini")
        self.extensions = self.files("Extensions", None)
        self.apps = self.files("CustomApps", "index.js")
        self.extensions["halo-tide.js"] = Path(__file__).with_name("halo-tide.js")

    def get_version(self):
        if self.root == Path("/usr/share/spotify") and shutil.which("dpkg-query"):
            q = subprocess.run(
                ["dpkg-query", "-W", "-f=${Version}", "spotify-client"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if q.returncode == 0:
                return q.stdout.strip().split(":")[-1]
        if self.prefs.is_file():
            with self.prefs.open(errors="replace") as f:
                for line in f:
                    if line.startswith("app.last-launched-version="):
                        return line.partition("=")[2].strip().strip('"')
        return ""

    def files(self, kind, marker):
        result = {}
        for base in (self.tool.parent, self.folder):
            folder = base / kind
            if not folder.is_dir():
                continue
            for item in sorted(folder.iterdir()):
                if item.is_symlink() or not re.fullmatch(
                    r"[\w][\w .+-]{0,95}", item.name
                ):
                    continue
                if (
                    marker
                    and (item / marker).is_file()
                    or not marker
                    and item.is_file()
                    and item.suffix in (".js", ".mjs")
                ):
                    result[item.name] = item
        return result

    def configured(self, key):
        return tuple(
            s.strip() for s in self.settings.get(key, "").split("|") if s.strip()
        )

    def profile(self):
        if not self.info.exists():
            return {}
        if self.info.is_symlink() or self.info.stat().st_uid != os.getuid():
            raise Unavailable("Unrecognized Halo profile. No changes made.")
        saved = json.loads(self.info.read_text())
        if not isinstance(saved, dict) or not all(
            isinstance(saved.get(k), str)
            for k in ("active", "backup", "version", "theme", "scheme")
        ):
            raise Unavailable("Halo’s previous backup record is invalid.")
        return saved

    def check(self, write=False, restore=False):
        if self.kind == "Snap":
            raise Unavailable(
                "Snap is unsupported. Use Spotify’s deb or Flatpak build."
            )
        if not restore and "HALO_OFFLINE" in os.environ:
            raise Unavailable(
                "Spicetify may fetch its CSS map. Exit offline mode to run a build."
            )
        if not restore and (
            not self.tool.is_file() or not os.access(self.tool, os.X_OK)
        ):
            raise Unavailable("Install Spicetify and run its initial setup first.")
        if (
            not (self.root / "spotify").is_file()
            or not self.active.is_dir()
            or self.active.is_symlink()
        ):
            raise Unavailable("Check spotify_path in the Spicetify configuration.")
        if not re.fullmatch(r"[A-Za-z0-9.+_-]{1,100}", self.version):
            raise Unavailable("Start Spotify once so Halo can identify its version.")
        if write:
            if (
                not os.access(self.root, os.W_OK | os.X_OK)
                or self.root.stat().st_mode & 0o002
            ):
                raise Unavailable(
                    "A private writable Spotify install is required. Halo never changes permissions."
                )
            closed()

    def source(self):
        for folder in (self.active, self.original):
            if folder.is_symlink():
                continue
            if all((folder / file).is_file() for file in ("xpui.spa", "login.spa")):
                return folder
        if self.settings.get("version") == self.version:
            state = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
            backup = state / "spicetify/Backup"
            if all((backup / file).is_file() for file in ("xpui.spa", "login.spa")):
                return backup
        raise Unavailable(
            "No matching Spotify archives. Restore or update Spotify using its original installer first."
        )

    def validate(self, selection, theme):
        if selection.theme == "Halo":
            with zipfile.ZipFile(io.BytesIO(theme)) as z:
                palette = configparser.ConfigParser(interpolation=None)
                palette.read_string(z.read("Halo/color.ini").decode())
        elif selection.theme in self.themes:
            palette = ini(self.themes[selection.theme] / "color.ini")
        else:
            raise Unavailable("Selected theme no longer exists.")
        if selection.scheme not in palette.sections() or not re.fullmatch(
            r"[\w .+-]{1,96}", selection.scheme
        ):
            raise Unavailable("Choose an installed colour scheme.")
        if (
            not set(selection.extensions) <= self.extensions.keys()
            or not set(selection.apps) <= self.apps.keys()
        ):
            raise Unavailable("A selected extension or app is missing.")

    @contextmanager
    def exclusive(self):
        # Serialize Halo transactions, even if run from separate windows.
        fd = os.open(self.root, os.O_DIRECTORY | os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def prepare(self, selection, theme, install=False):
        if not install:
            return self.build(selection, theme, False)
        self.check(write=True)
        with self.exclusive():
            return self.build(selection, theme, True)

    def build(self, selection, theme, install):
        self.check(write=install)
        self.validate(selection, theme)
        src = self.source()
        before = digest(self.active)
        old = self.profile()
        update = bool(old and old.get("version") != self.version)
        if install and self.original.exists() != self.info.exists():
            raise Unavailable(
                "Incomplete backup. Review the existing Halo files before applying."
            )
        if update and src != self.active:
            raise Unavailable(
                "A fresh copy of Spotify’s application archives is required after an update."
            )
        if install and old and not update and old.get("active") != before:
            raise Unavailable(
                "Spotify changed after the last apply. Your original backup was preserved. Review it before proceeding."
            )
        with tempfile.TemporaryDirectory(
            prefix=".halo-stage-", dir=self.root if install else None
        ) as tmp:
            temp = Path(tmp)
            client = temp / "client"
            apps = client / "Apps"
            apps.mkdir(parents=True)
            # Recent Linux builds keep the app routing metadata in a
            # separate snapshot that the official CLI reads during backup.
            for snapshot in self.root.glob("v8_context_snapshot*.bin"):
                if snapshot.is_file() and not snapshot.is_symlink():
                    shutil.copyfile(snapshot, client / snapshot.name)
            for archive in src.glob("*.spa"):
                if archive.is_symlink():
                    raise Unavailable("Linked archives are unsupported.")
                shutil.copyfile(archive, apps / archive.name)
            for extra in self.active.glob("*.html"):
                if not extra.is_symlink():
                    shutil.copyfile(extra, client / extra.name)
            config = temp / "config/spicetify"
            theme_dir = config / "Themes" / selection.theme
            if selection.theme == "Halo":
                theme_dir.mkdir(parents=True)
                with zipfile.ZipFile(io.BytesIO(theme)) as z:
                    for name in ("user.css", "color.ini"):
                        (theme_dir / name).write_bytes(z.read("Halo/" + name))
            else:
                selected = self.themes[selection.theme]
                digest(selected)
                shutil.copytree(selected, theme_dir)
            for name in selection.apps:
                digest(self.apps[name])
                shutil.copytree(self.apps[name], config / "CustomApps" / name)
            for name in selection.extensions:
                (config / "Extensions").mkdir(exist_ok=True)
                shutil.copyfile(self.extensions[name], config / "Extensions" / name)
            prefs = temp / "prefs"
            prefs.write_text('app.last-launched-version="' + self.version + '"\n')
            settings = configparser.ConfigParser(interpolation=None)
            settings["Setting"] = {
                "spotify_path": str(client),
                "prefs_path": str(prefs),
                "current_theme": selection.theme,
                "color_scheme": selection.scheme,
                "check_spicetify_update": "0",
                "inject_css": "1",
                "inject_theme_js": "1",
                "replace_colors": "1",
            }
            settings["AdditionalOptions"] = {
                "extensions": "|".join(selection.extensions),
                "custom_apps": "|".join(selection.apps),
            }
            with (config / "config-xpui.ini").open("w") as stream:
                settings.write(stream)
            env = {
                **os.environ,
                "HOME": tmp,
                "SPICETIFY_CONFIG": str(config),
                "XDG_CONFIG_HOME": str(temp / "config"),
                "XDG_STATE_HOME": str(temp / "state"),
                "XDG_DATA_HOME": str(temp / "data"),
                "XDG_CACHE_HOME": str(temp / "cache"),
            }

            def run(*args):
                result = subprocess.run(
                    [self.tool, *args],
                    cwd=temp,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=180,
                    text=True,
                    errors="replace",
                )
                log = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", result.stdout)
                if result.returncode or re.search(r"(?im)^\s*(fatal|error)\s", log):
                    reasons = [
                        l.strip()
                        for l in log.splitlines()
                        if l.strip().lower().startswith(("error", "fatal"))
                    ]
                    raise Unavailable(
                        "Spicetify failed. "
                        + (" · ".join(reasons)[:600] or log.strip()[-320:])
                    )
                return log

            if (
                Path(run("-c").strip()).resolve()
                != (config / "config-xpui.ini").resolve()
            ):
                raise Unavailable("Spicetify did not honor the isolated configuration.")
            log = run("-n", "backup", "apply")
            built = apps / "xpui"
            result = json.loads((built / "spicetify-config.json").read_text())
            if (result.get("theme_name"), result.get("scheme_name")) != (
                selection.theme,
                selection.scheme,
            ) or not (built / "index.html").is_file():
                raise Unavailable("Theme verification failed.")
            if (
                selection.theme == "Halo"
                and (built / "user.css").read_bytes()
                != (theme_dir / "user.css").read_bytes()
            ):
                raise Unavailable("Spicetify did not install the requested stylesheet.")
            for name in selection.extensions:
                if not (built / "extensions" / name).is_file():
                    raise Unavailable("Missing extension " + name)
            for name in selection.apps:
                if not (built / ("spicetify-routes-" + name + ".js")).is_file():
                    raise Unavailable("Missing app " + name)
            for extra in client.glob("*.html"):
                shutil.copyfile(extra, apps / extra.name)
            warnings = [
                line.strip()
                for line in log.splitlines()
                if line.strip().startswith("warning")
            ]
            notice = (" " + warnings[0][:160]) if warnings else ""
            if not install:
                return "Test build verified. Spotify is unchanged." + notice
            if self.version != self.get_version() or digest(self.active) != before:
                raise Unavailable(
                    "Spotify changed during the build. Nothing installed."
                )
            self.check(write=True)
            backup = old.get("backup") if self.original.exists() else before
            if self.original.exists() and digest(self.original) != backup:
                raise Unavailable("The backup changed. Nothing installed.")
            record = {
                "version": self.version,
                "active": digest(apps),
                "backup": before if update else backup,
                **vars(selection),
            }
            staged = temp / "profile.json"
            staged.write_text(json.dumps(record))
            if self.info.is_symlink() or self.original.is_symlink():
                raise Unavailable("Unsafe backup path.")
            archive = None
            if update:
                archive = Path(
                    tempfile.mkdtemp(prefix=".halo-previous-", dir=self.root)
                )
                shutil.copyfile(self.info, archive / "profile.json")
                self.original.rename(archive / "Apps")
            first = not self.original.exists()
            try:
                exchange(apps, self.active)
                try:
                    if first:
                        apps.rename(self.original)
                    staged.replace(self.info)
                except OSError:
                    if first and self.original.exists():
                        self.original.rename(apps)
                    exchange(apps, self.active)
                    raise
            except OSError:
                if archive and not self.original.exists():
                    (archive / "Apps").rename(self.original)
                raise
            return "Applied. Reopen Spotify to see the changes." + notice

    def restore(self):
        self.check(write=True, restore=True)
        with self.exclusive():
            return self.restore_locked()

    def restore_locked(self):
        self.check(write=True, restore=True)
        saved = self.profile()
        if (
            not saved
            or saved.get("version") != self.version
            or digest(self.active) != saved.get("active")
            or digest(self.original) != saved.get("backup")
        ):
            raise Unavailable(
                "The client or backup changed. Restore stopped without replacing any files."
            )
        with tempfile.TemporaryDirectory(prefix=".halo-restore-", dir=self.root) as tmp:
            exchange(self.original, self.active)
            try:
                self.original.rename(Path(tmp) / "old")
            except OSError:
                exchange(self.original, self.active)
                raise
            self.info.unlink()
        return "Original app files restored. Reopen Spotify."
