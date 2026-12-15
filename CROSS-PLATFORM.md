# Working on HALO together

## Ubuntu standalone player

From the project root run the following on Ubuntu 24.04 Desktop.

```sh
chmod +x run-ubuntu run-player
./run-ubuntu --player --setup
./run-ubuntu --player --check
./run-ubuntu --player --smoke
./run-ubuntu --player
```

Setup needs internet access and Ubuntu's Universe repository for Qt WebEngine. The check command runs offline tests. The muted smoke test opens a temporary player profile, plays the demo, seeks across a chunk boundary, and checks scenes, lyric navigation, theme and queue controls. A pass does not verify speakers. Play the demo normally to check routing. For missing sound check Settings → Sound and the app volume. For missing scenes check GPU drivers and WebGL 2 support. Orbit is the software fallback.

### Development

Edit `apps/linux-player/` and restart the player. The Python Qt window in `app.py` loads bundled HTML and connects to `media.py` via Qt WebChannel. No localhost server is required. `stream.py` implements the Mac player's indexed YouTube audio protocol. `engine.js` schedules PCM against the audio clock. `player.js` manages library and Studio controls. `motion.js` and `scenes.js` use eight audio bands and WebGL 2. The Swift and Linux UIs have separate implementations. Changes to one need to be ported and tested in the other.

The player saves library references under `~/.local/share/halo-player` and preferences in the user's Qt profile. Reopen files from the same paths. Keep local music, profiles and `target/` out of Git. The portable player and GTK companion remain separate.

### Playback and privacy

- Search sends queries to YouTube, SoundCloud, Audius and Apple's US and India catalogs. Individual public YouTube, YouTube Music and SoundCloud HTTPS links are supported. Catalog entries use metadata to find a playable recording, which may differ from the release. Provider restrictions, live content, unavailable formats and regional blocks may prevent playback.
- HALO can prefetch the top YouTube result, hovered tracks and the next queued track. The lightning symbol indicates recent preparation. Indexed YouTube M4A files up to 96 MiB are requested in roughly ten-second ranges. On some HLS sources, failed seeks require decoding from the beginning and can take longer.
- Place a matching `.lrc` beside a local track or use **Import LRC**. Online lyrics use LRCLIB. Local tracks require confirmation before lookup. Click a line to seek, or use the timing buttons to adjust by 100 ms.
- Choose **Themes** to edit or import a seven-color INI palette. Try `apps/linux-player/HALO-Afterglow.ini`. Studio saves named visual presets. Double-click the stage to hide controls, press Escape to restore them, or use F11 for fullscreen.
- The standalone visualizer uses audio played inside HALO. For desktop lighting and following other apps use the GTK setup below.

## Portable player

Open `HALO.html` directly on all three systems. The same offline file runs via `run-windows.cmd`, `./run-macos --portable` or `./run-ubuntu --portable`. Edit this file to change the portable player across platforms. It contains the demo audio. No WSL or setup command is required.

## Optional GTK desktop app

The following launchers run the GTK app in apps/lyrics-app and the Rust service in crates/halod. Commit source changes and Cargo.lock together. Keep target/ and HALO.app local to each machine. Use the same branch and compare git rev-parse HEAD when troubleshooting.

| Machine | One-time setup | Build check | Launch |
| --- | --- | --- | --- |
| Apple silicon Mac | `./run-macos --setup` | `./run-macos --check` | `./run-macos` |
| Ubuntu 24.04 desktop | `./run-ubuntu --setup` | `./run-ubuntu --check` | `./run-ubuntu` |
| Windows with WSL 2 | `.\run-windows-wsl.cmd --setup` | `.\run-windows-wsl.cmd --check` | `.\run-windows-wsl.cmd` |

Run these from the repository root. Setup installs dependencies and builds the shared service. Normal launches use incremental Cargo builds. The first build needs network access. If Cargo is too old for the lockfile, install stable Rust through https://rustup.rs and reopen the terminal. On Ubuntu, if rustup is unavailable from apt, install stable Rust first and repeat setup.

On Mac, install Xcode Command Line Tools and Homebrew in /opt/homebrew before setup. The optional audio tap requires macOS 14.2 or newer. On Ubuntu, use a desktop session with D-Bus and an MPRIS music player. PulseAudio or PipeWire with PulseAudio compatibility provides output monitoring.

For a shared smoke test, open Try demo and compare the lyric layout and motion. The Mac demo has audio. The Ubuntu demo is silent by design. System audio capture uses different OS adapters.

## Windows with WSLg

Use Windows 11 or Windows 10 build 19044 or newer. This runs the Linux GTK app in a Windows desktop window through WSL 2. Docker is optional and unused.

1. If needed, open PowerShell as administrator and run `wsl --install -d Ubuntu-24.04`. Restart if prompted. Open Ubuntu once to create the Linux username and password.
2. Run `wsl -l -v` and check the distribution name and version 2. For an existing compatible distro called Ubuntu, set `$env:HALO_WSL_DISTRO = "Ubuntu"` in PowerShell before running the launcher. Use `wsl --update` if WSLg is missing.
3. From a regular PowerShell window in a local Windows checkout, run the setup, check and launch commands in the table. Enter your Linux password for sudo. Keep the checkout on a local drive, for example `C:\dev\HALO`.
4. Alternatively, for a checkout inside the Ubuntu filesystem, open Ubuntu in that folder and use the Ubuntu commands directly.

The build check does not open a window. Try demo is silent. Test playback integration using a Linux MPRIS player in the same session. A private D-Bus fallback allows the demo to run but cannot see players on another session bus. Native Windows media sessions and system audio capture have no bridge here. For shared source development, use Git and keep separate checkouts per operating system.

See [Microsoft's WSL GUI setup](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps).

## Separate Mac player

If you have the local standalone Mac build or its sources, `./run-macos --native` opens that version. Its search, progressive YouTube player, and Metal Motion Studio are Mac-specific. Changes there will not appear in the GTK app. The shared launcher does not modify HALO.app.
