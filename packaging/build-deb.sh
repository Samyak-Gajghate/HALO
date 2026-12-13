#!/bin/sh
# Private development package. Do not redistribute before licence review.
set -eu
cd "$(dirname "$0")/.."
out=${1:-target/halo-local.deb}
cargo build --workspace --locked
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base="$tmp/usr/lib/halo"
mkdir -p "$tmp/DEBIAN" "$tmp/usr/bin" "$tmp/usr/share/applications" "$tmp/usr/lib/systemd/user" "$base/apps/lyrics-app" "$base/target/debug"
cat > "$tmp/DEBIAN/control" <<CONTROL
Package: halo-local
Version: 0.1.0~preview8
Architecture: $(dpkg --print-architecture)
Maintainer: Halo local build <local@localhost>
Depends: libc6 (>= 2.39), libgcc-s1, python3 (>= 3.11), python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-4.0, gir1.2-pango-1.0, gir1.2-gdkpixbuf-2.0, ca-certificates
Recommends: pulseaudio-utils
Description: Halo local synced lyrics preview for Linux
CONTROL
install -m755 target/debug/halod target/debug/halo target/debug/halo-layer-shell "$tmp/usr/bin/"
strip --strip-debug "$tmp/usr/bin/halod" "$tmp/usr/bin/halo" "$tmp/usr/bin/halo-layer-shell"
ln -s ../../../../bin/halod "$base/target/debug/halod"
cp apps/lyrics-app/*.py apps/lyrics-app/halo-tide.js "$base/apps/lyrics-app/"
cp -r packs site "$base/"
cp packaging/halod.service "$tmp/usr/lib/systemd/user/"
cat > "$tmp/usr/bin/halo-window" <<'SCRIPT'
#!/bin/sh
exec /usr/bin/python3 -B /usr/lib/halo/apps/lyrics-app/halo.py
SCRIPT
chmod 755 "$tmp/usr/bin/halo-window" "$tmp"
cat > "$tmp/usr/share/applications/org.example.Halo1.Window.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Halo
Comment=Synced lyrics and album colours
Exec=halo-window
Icon=audio-x-generic
Terminal=false
Categories=AudioVideo;Audio;
DESKTOP
dpkg-deb --root-owner-group -Zgzip --build "$tmp" "$out"
