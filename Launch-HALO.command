#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
export XDG_DATA_DIRS="/opt/homebrew/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
cargo build --locked --quiet --bin halod
cargo build --locked --quiet -p halo-audio --example preview
helper=target/halo-audio-mac
if [ ! -x "$helper" ] || [ tools/macos/MacAudio.swift -nt "$helper" ] || [ tools/macos/AudioInfo.plist -nt "$helper" ]; then
    swiftc -O tools/macos/MacAudio.swift -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker tools/macos/AudioInfo.plist -o "$helper"
fi
if [ ! -s target/last-light.wav ] || [ tools/render-sync.py -nt target/last-light.wav ]; then
    python3.14 tools/render-sync.py target/last-light.tmp.wav --demo-audio
    mv target/last-light.tmp.wav target/last-light.wav
fi
sed "s|launchd:env=DBUS_LAUNCHD_SESSION_BUS_SOCKET|unix:tmpdir=/tmp|;s|>session.d<|>/opt/homebrew/share/dbus-1/session.d<|" /opt/homebrew/share/dbus-1/session.conf > target/mac-session.conf
exec dbus-run-session --config-file="$PWD/target/mac-session.conf" -- /opt/homebrew/bin/python3.14 apps/lyrics-app/halo.py
