# Manual test plan (Ubuntu 24.04/26.04)

Record the command, exact output, distro, GNOME version, session type, player version and PASS/FAIL. All outputs below are *expected patterns*, not observed results.

1. **Environment:** `lsb_release -a; echo "$XDG_SESSION_TYPE"; gnome-shell --version`  
   Expected: Ubuntu 24.04 or 26.04, `wayland` (or `x11` on 24.04), GNOME version. Record exact numbers.
2. **Rust:** `cargo --version; rustc --version`  
   Expected: version strings, not `command not found`. Pin audited versions before release.
3. **Format:** `cargo fmt --all -- --check`  
   Expected: exit 0, no formatting differences. If failure, capture diff via `cargo fmt --all -- --check` before changing.
4. **Lint:** `cargo clippy --workspace --all-targets -- -D warnings`  
   Expected: exit 0 and no warnings. Treat failures as blockers.
5. **Tests:** `cargo test --workspace`  
   Expected: all unit/golden tests report `ok`; record real counts and any failures.
6. **Daemon:** `cargo run -p halod --bin halod`  
   Expected: process stays resident, session-bus name owned; no TCP/HTTP listener. Requires a user D-Bus session.
7. **Introspect (second terminal):** `busctl --user introspect org.example.Halo1.Core /org/example/Halo1/Core org.example.Halo1.Core`  
   Expected: the four properties, GetNowPlaying, GetLyrics, ListPacks, Doctor, and five XML signals (including Spectrum). Compare signatures to `crates/halo-proto/dbus/org.example.Halo1.Core.xml`.
8. **Doctor:** `cargo run -p halod --bin halo -- doctor`  
   Expected: one line each for player, lyrics, glow and session; unknown/unverified states clearly labelled.
9. **Fake player:** `cargo run -p halo-fake-player -- tools/fake-player/scripts/zero-late-seeked.txt`  
   Expected: MPRIS name available during script and `Seeked` delayed after Position=0. Run `busctl --user list | grep org.mpris` concurrently. Capture differences, because fake-player D-Bus semantics are unverified.
10. **Spotify deb/Flatpak (S2):** while playing, run `busctl --user list | grep org.mpris.MediaPlayer2` and `busctl --user introspect org.mpris.MediaPlayer2.spotify /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player` **VERIFY player bus name**.  
    Expected: active player visible, metadata changes observable, accurate clock after play/pause/seek; record `Position=0` behaviour per build.
11. **Browser (S2):** play a track in a browser, repeat `busctl --user list | grep org.mpris.MediaPlayer2`.  
    Expected: a browser-owned MPRIS name; compare event timing and track metadata. Record if browser does not export MPRIS.
12. **S1:** launch the chosen Tauri/WebKitGTK shell with a 1080p lyrics demo; measure FPS and CPU while playing.  
    Expected gate: >=55 fps, <15% CPU; *blocked until Tauri shell is integrated*. Do not substitute plain HTML screenshots.
13. **S2:** replay 0-position, late-Seeked, quick skips and pauses; compare video/audio sync with timer.  
    Expected gate: within 150 ms after seeks/pauses; record failures.
14. **S3:** install a development GNOME extension on GNOME 46 and 50 test systems; check click-through, fullscreen, multi-monitor and compositor stutter.  
    Expected gate: input passes, all monitors draw, no visible stutter; *blocked by glow implementation*.
15. **S4:** measure word-level and line-level coverage on the same 100-song set; record each match, provenance and licence status.  
    Expected: observed proportions, not a predicted pass; *blocked by unverified providers*.
16. **S5:** audit the licence for AMLL and each dependency, plus GNOME extension rules.  
    Expected: written licence table and explicit project licensing decision by owner, not guessed by scaffold.
17. **S6:** test monitor capture using a synthetic output sink, check no microphone permission prompt, no audio persisted, and Flatpak restrictions.  
    Expected: observed capture/permissions report; *blocked by audio module stub*.
18. **ZIP validator:** add malformed `.halopack` archives (traversal, absolute paths, symlinks, SVG, >5MiB expanded data, CSS import) to automated tests after compiling.  
    Expected: all rejected, directory removed after error.
19. **App renderer:** build the plain TypeScript UI with a verified Tauri D-Bus bridge; change tracks and pause playback.  
    Expected: title/artist and line highlight update from D-Bus; *blocked pending bridge*.
20. **Packaging:** inspect `packaging/` and run Debian packaging only after S5 and apt dependency verification.  
    Expected: install/remove test on both Tier 1 distributions; script currently intentionally exits 2.
