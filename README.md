# HALO

Play local music with synchronized lyrics and visuals that move with the beat. **HALO Portable runs offline in your browser on Windows, macOS and Ubuntu.** You only need one file. No terminal, installer, WSL or Docker is required.

## Ubuntu standalone music player

For the streaming player, use **Ubuntu 24.04 Desktop** and open a terminal in the extracted project folder containing `run-player`. No Docker, Rust or browser setup is required.

```sh
chmod +x run-ubuntu run-player
./run-ubuntu --player --setup
./run-ubuntu --player
```

Setup uses sudo for Ubuntu packages and installs the audio resolver in a project virtual environment. Launch as your normal desktop user. After setup, only the last command is needed. Choose **Play demo** for a quick audio check, then **Motion → Studio** or **Lyrics**. Use **Import music** for local files. See [Ubuntu development and tests](CROSS-PLATFORM.md#ubuntu-standalone-player).

Use `--player` for standalone playback. The older GTK companion below follows external players and uses a silent preview on Ubuntu.

## Start listening with HALO Portable

1. **[Download HALO as a ZIP](https://github.com/SayanChakraborty08/HALO/archive/refs/heads/main.zip)** and extract it. On Windows, right-click the ZIP and choose **Extract All**.
2. Open the extracted **HALO-main** folder and double-click **HALO.html**. If it opens in a text editor, right-click the file and choose **Open with → Google Chrome**.
3. Press **Play** to try the built-in demo, or choose **＋ Music** to play your own MP3 or WAV files.

**Prefer a single file?** Open [HALO.html on GitHub](https://github.com/SayanChakraborty08/HALO/blob/main/HALO.html), click **Download raw file** near the top right, then open the saved file. You can move it anywhere and reopen it without an internet connection.

### Try the controls

| To do this | In HALO Portable |
| --- | --- |
| Queue songs | Select multiple files with **＋ Music** or drag them into the window. |
| Show timed lyrics | Drop `Song.mp3` and `Song.lrc` together, or click **Lyrics** to load an LRC file. Click a lyric to jump to that line. |
| Customize visuals | Open **Studio & queue** and choose Eclipse, Resonance or Silk. Adjust the palette, speed and response. |
| Change tracks | Open **Studio & queue** and select a song, or use the previous and next buttons. |

Your files stay on your device. The queue lasts until you close or reload the page. If a song won't play, try the demo first, check the player volume and your computer's audio output, then try an MP3 or WAV file. Format support varies by browser.

### Other ways to launch the same player

These shortcuts work from the extracted project folder. Opening **HALO.html** directly works on all three systems.

| Windows | macOS | Ubuntu Desktop |
| --- | --- | --- |
| Double-click `run-windows.cmd` | `./run-macos --portable` | `./run-ubuntu --portable` |

## Optional GTK desktop installation

**You can stop here if you only want the portable player.** The GTK desktop app follows music from another compatible player and supports platform-specific integrations. The portable player doesn't include system audio capture, desktop overlays or online music search. The standalone Swift player is a separate Mac project.

Choose [macOS](#macos), [Ubuntu](#ubuntu) or [Windows with WSL](#windows-with-wsl). Use the extracted folder from the quick start, or clone the project with Git.

```sh
git clone https://github.com/SayanChakraborty08/HALO.git
cd HALO
```

Run the commands below from the folder containing `Cargo.toml`. The first setup downloads dependencies and builds the Rust service. Later launches reuse that build. Each computer needs its own checkout.

### macOS

Use an **Apple silicon Mac** with [Homebrew](https://brew.sh/) installed under `/opt/homebrew`. If you need Git or the Apple developer tools, run `xcode-select --install` in Terminal and finish the installer before cloning.

```sh
./run-macos --setup
./run-macos --check
./run-macos
```

Setup uses Homebrew for Python 3.14, GTK, PyGObject, Cairo, D-Bus and Rust. To launch again, run `./run-macos`. Choose **Try demo** to hear the instrumental. To react to system playback, enable **Mac audio** on macOS 14.2 or newer and allow system audio recording when prompted. See [Mac audio setup](tools/macos/README.md).

The standalone Swift player is a separate Mac project. The Ubuntu standalone player implements search, streaming and Motion Studio separately using Qt and WebGL.

### Ubuntu

Use **Ubuntu 24.04 Desktop** with a graphical login. If you plan to clone the project and Git is missing, install it with `sudo apt update && sudo apt install git` before cloning.

```sh
./run-ubuntu --setup
./run-ubuntu --check
./run-ubuntu
```

Setup uses sudo to install build tools, GTK, Python bindings, D-Bus and PulseAudio utilities. It sets up Rust if Cargo is missing. Run the app as your regular user. Play a song in an MPRIS-compatible Linux player in the same desktop session. **Try demo** is silent on Linux. For live lighting, use PulseAudio or PipeWire with PulseAudio compatibility.

### Windows with WSL

Use **Windows 11 or Windows 10 build 19044 or newer** with [WSL 2 and WSLg](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps). HALO runs as a Linux app in a Windows desktop window. Install [Git for Windows](https://git-scm.com/download/win) before cloning.

1. If needed, run `wsl --install -d Ubuntu-24.04` in an administrator PowerShell. Restart if prompted.
2. Open Ubuntu once and create the Linux username and password. Run `wsl -l -v` in PowerShell and check that Ubuntu uses WSL version 2.
3. Open a regular PowerShell in your Windows checkout, for example `C:\dev\HALO`. If the distribution is listed as `Ubuntu`, run `$env:HALO_WSL_DISTRO = "Ubuntu"` in that shell.
4. Run the following commands. Use your Linux password when sudo prompts.

```powershell
.\run-windows-wsl.cmd --setup
.\run-windows-wsl.cmd --check
.\run-windows-wsl.cmd
```

For a checkout inside the Ubuntu filesystem, use the Ubuntu commands from a WSL terminal. **Try demo** is silent. Playback integration requires an MPRIS player on the same Linux session bus. HALO does not directly read Windows media sessions or Windows system audio.

### Troubleshooting

- **Build fails while reading Cargo.lock** — Install [stable Rust](https://rustup.rs/) in the environment where HALO runs. Restart the terminal and rerun setup.
- **No window appears** — The check command only verifies the build. Launch without `--check`. On Windows, run `wsl --update` and check the distribution name.
- **No lyrics appear** — Start a compatible player, check playback sources in Settings or import a local LRC file. Online lyric providers require opting in.

See [Working on HALO together](CROSS-PLATFORM.md) for platform differences and development checks.

## Linux preview and features

The following guide covers the original Linux preview. GNOME extensions, MPRIS controls and Spotify integration depend on the Linux desktop. The optional private Ubuntu package provides `halo-window` and `halo doctor`.

## Preview 8 · timing lyrics

Open a song in a music player and press **Ctrl+T** in Halo, or choose **Time lyrics by tapping** in Settings. Use plain text that you have permission to use. Drafts are in memory and close with the editor.

1. Paste a line per phrase or edit the current lyrics. Choose **Word by word** or **Line by line**. Spaces separate words. Choose **Start** before the first vocal.
2. While playing, press **Space** at the start of each word. In word mode, tap once more when each phrase ends. Line mode needs only one tap at the start of each line. **Backspace** undoes a tap. The moving strip shows your taps against the playback clock.
3. Review the timestamps. **Save LRC** writes a new local file. **Apply** followed by **Confirm** replaces the cached lyrics for the current track. It does not retain translations or singer annotations. Keep the original file if you need them.

If a player keeps reporting zero, Halo estimates elapsed time. **Ctrl+F → Sync lyrics to what I hear** lets you click the current line on its first syllable without seeking the music. **Follow player** resets manual alignment. A reported seek or track change also clears the override. Existing timing offsets still apply to playback. The editor subtracts these offsets when recording taps. The built-in silent demo cannot overwrite song lyrics.

## Music and light

In **Settings**, turn on **Enable edge lighting**, choose **Music** under **Edge animation**, then select a **Light pattern**. With playback running, Halo analyses the default output, which includes sound from other apps. Use **Try demo** for a silent simulation. Demo mode switches off live analysis.

| Pattern | What to watch |
|---|---|
| Prism | Bass lights the lower and left edges. High notes move the light up and right. |
| Orbit | A pair of trails circle the perimeter at a tempo-dependent speed. |
| Echo | Percussion sends waves in opposite directions. |
| Silk | Ten frequency bands weave together as the mix changes. |
| Classic | Soft washes follow the song’s energy. |

Choose **Dim glow on pause** to keep a soft light when playback stops. Reduce motion switches to a steady wash. For desktop effects on GNOME, install the matching extension alongside the app. Choose **Follow focused window** or select a display. Fullscreen lighting is opt-in. **Lyrics in top bar** and **Desktop lyrics** are independent. Both send the current line to the desktop during playback and clear when paused. Lyrics may appear in screen recordings.

The 24-second lightshow video is an offline render with an original instrumental and authored word cues. To recreate it, run `/usr/bin/python3 tools/render-sync.py demo.mp4 --lyrics --rims` after building the analysis example.

## Spotify integration

Open **Settings → Manage Spicetify** for optional Spotify customization. Halo's own effects work without it. Modifying the Spotify client may conflict with Spotify's terms. Only enable themes, extensions and apps you trust. Their scripts can run inside Spotify.

1. Choose an installed theme or one of Halo's eleven colour schemes. **Album** captures the current cover palette when available. A style pack can suggest an installed theme and colour scheme. The manager never applies a pack automatically.
2. Review **Apps** and **Extensions**. Enable Marketplace or Lyrics Plus if installed. **Halo Tide** draws a ribbon at the bottom of Spotify that follows playback time and seeking. It uses no audio capture or network requests. The beat-driven scenes run in Halo.
3. **Test build** checks a disposable copy with the local Spicetify CLI. Spicetify may fetch a CSS map from GitHub. This step leaves the installed client alone. Building is disabled in offline mode.
4. To apply, quit Spotify completely and reopen the manager. Check the target folder and the selected add-ons. **Back up & apply** requires a separate confirmation. The manager makes an isolated configuration for the build, preserves your normal CLI settings, then exchanges the app folder with the verified build. Restart Spotify yourself. Only selected customizations are included.
5. To undo, quit Spotify, reopen the manager and confirm **Restore**. Use this before uninstalling Halo. This restores the pre-Halo app files, which may already contain earlier customizations. It refuses to replace an unexpected version or changed files. Your original is saved under `.halo-original` beside the Apps folder. Keep `.halo-profile.json` with it. After a version update with fresh archives, reapplying archives the prior backup under `.halo-previous-*` and keeps a fresh original.

A writable Linux client, compatible Spicetify and matching Spotify archives are required. Snap is unsupported. Halo never grants privileges or changes installation permissions. A read-only installation can use export or a temporary test build when source files are readable. Existing user snippets and third-party Marketplace preferences are managed separately. No automatic reinstalls.

## Lyrics and playback

Press **K** to put the lyrics over the animated scene. Press **F11** to fill the screen. Press **K** again to return. **V** switches to artwork alone. The 13 kinetic layouts use their own animations. Other layouts use Firefly in karaoke mode. Firefly sweeps a light across the sung syllables.

Press **L** to open the layout preview. Use the left and right arrows or hover over a style. Choose Last Light, River Moon, Night Drive or Current lyrics in the preview. This does not seek the player. Click the star to pin a preview, then **Use** to apply it. The optional GNOME panel menu offers pinned layouts, player controls and a shortcut to this chooser while Halo is running.

For automatic word timing, enable **AMLL word sync · Spotify** in Settings. This separately opts in to sending a Spotify track ID to GitHub to fetch [AMLL timing data](https://github.com/amll-dev/amll-ttml-db/tree/main/spotify-lyrics). A compatible player must expose a track ID. The database covers only some recordings. Enable LRCLIB independently for line fallback. Local imports take priority. Turn on embedded translation or pronunciation in Settings for files that supply them. **Duet** follows singer IDs when supplied. Local-only mode disables both network providers.

After upgrading, close the previous app and restart any separately running Halo service before launching the new window. Update the optional GNOME extension separately to use its menu.

Start playback. In Settings, choose playback sources by app family. Reopen Settings to see new players. Open Settings and turn on **Enable edge lighting**. Select **Music** under **Edge animation** for output-driven motion. The meter shows signal status and a tempo estimate when the beat is stable. Adjust beat response, brightness and width. Idle, Flow and Still work without analysing output. Reduce motion limits animation.

Press **L** to choose and pin lyric layouts. **Ctrl+M** opens the mini player. **Ctrl+Left** and **Ctrl+Right** jump 15 seconds. The speaker menu controls volume if your player permits it. The optional **Desktop lyrics** switch sends the current line to the GNOME extension while playing on the unlocked desktop. Disable it before screen sharing.

Settings can export eleven colour schemes for Spicetify. Export only writes a ZIP. Applying a theme is separate and requires a compatible writable Spotify installation. See [feature review](REFERENCE-AUDIT.md) for remaining gaps.

## Motion gallery

Click the current scene name at the top. The six illustrated scenes are drawn live in Halo. The five record styles are still available below them. **Try demo** runs a silent preview using synthetic frequency levels.

- **Eventide** has wind-swept dunes, distant birds and a bass-responsive sun.
- **Nautilus** follows five luminous jellyfish through the water.
- **Singularity** bends orbiting light around a dark centre.
- **Kintsugi** scatters petals between moving blossom branches and distant mountains.
- **Phase Silk** weaves two translucent sheets of light from travelling waves.
- **Afterdrive** races across a neon grid towards a skyline that follows ten frequency bands.

Double-click the artwork or press **V** to expand it. **F11** toggles full screen. **Esc** returns from the expanded view. The speed selector changes visual motion from 0.5× to 2× without changing the music or lyric clock. The scene and speed are saved. Pause freezes movement. Reduce motion uses still compositions.

Scenes follow playback time without requiring audio capture. Enabling output-reactive glow in Settings adds live frequency response. These visuals run inside the Halo window. The optional GNOME extension continues to draw screen-edge light separately.

Run `/usr/bin/python3 tools/test-motion.py` to check the custom renderers without starting a music player.

## Listen

1. Start a song in a player that publishes MPRIS playback information.
2. Open Settings. Enable **LRCLIB & remote covers** to look up songs, or import your own UTF-8 timed LRC or TTML file up to 512 KiB. The default is offline. Starting with `HALO_OFFLINE=1 ./run-halo` locks the window in local mode.
3. Adjust global or per-track timing in 50 ms increments. Positive values advance the display. Press F11 for full screen. Settings can hide the lyrics or forget a saved track.
4. Open `site/index.html` to preview six styles. In Settings choose **Install .halopack**, then select a file from `site/`. The switcher applies manifest typography and edge settings. Arbitrary pack CSS is never executed. Removing a pack moves it to Trash.
5. For reactive light, install pulseaudio-utils and enable glow. The window has a built-in glow. Desktop edges require a separate experimental presenter. GNOME users can install the extension ZIP with `gnome-extensions install halo@example.org.zip`, sign out and back in, then run `gnome-extensions enable halo@example.org`. Disable it with `gnome-extensions disable halo@example.org`. Other Wayland desktops can try `halo-layer-shell` with GTK4 Layer Shell introspection and Python Cairo installed. Neither presenter is certified for daily use.

## Data and limits

LRCLIB mode sends the first artist and title to LRCLIB. Selected HTTPS cover hosts receive art requests. Local JPEG and PNG art is supported. Lyrics persist in the XDG cache under halo/lyrics.sqlite, preferences under halo/preferences.json in the config directory and installed packs in halo/packs in user data. While enabled and playing in Music mode, glow uses the default output monitor via parec. System sounds are included. Samples stay in memory. No telemetry. To remove the package use `sudo apt remove halo-local`. The optional extension is removed separately with `gnome-extensions uninstall halo@example.org`. User data remains.

Standard LRC gives line timing. Enhanced LRC such as `[00:01]<00:01>Light <00:02>up<00:03>` gives word highlighting. Absolute media-time TTML supports timed spans, singer IDs, inline translation and pronunciation. Separate backing vocal tracks, frame-based timing and nested relative times are not supported. GTK is the working renderer. The TypeScript prototype is separate.

## Verify and build

Run `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --locked --workspace` and `cargo build --locked --workspace`. Test the isolated UI with `GDK_BACKEND=x11 xvfb-run -a dbus-run-session -- /usr/bin/python3 tools/test-window.py`. Build the private preview with `packaging/build-deb.sh`. This unsigned package is for local testing only. See RELEASE-STATUS.md before distribution.
## Listening view

Choose **Try demo** for an original 32-second silent preview. It uses synthetic spectrum data, plays no audio and never sends simulated transport commands to your player. Exit demo returns to the current song. It does not pause any music already playing.

- **Album** picks up the art colours. Ember, Iris, Lagoon and Paper override the window palette. The selection persists independently of the installed style pack.
- Use previous, play/pause and next to control the current MPRIS player. A player can decline remote commands. Click the progress bar to seek when duration is available.
- Select a lyric to jump to it or use **Ctrl+F** to search. The finder shows the first 300 matches. Plain LRC highlights lines. Enhanced LRC progressively colours timed text.
- **A–B** marks a start. Choose **Set B** at least two seconds later to repeat that section. Choose **Stop loop** to clear it. Loop timing depends on the player's seek support and position reports.
- Enable output-reactive glow in Settings for live spectrum bars. With glow disabled the decorative record uses playback time only. Reduce motion removes reactive movement.
- Source installs also need python3-cairo and python3-gi-cairo. The optional virtual test screenshot requires python3-pil.

### Design references

Independent GTK implementation. Themes and player integration drew on [Spicetify](https://github.com/spicetify/marketplace) and [Waylyrics](https://github.com/waylyrics/waylyrics). Visual references included [CAVA](https://github.com/karlstav/cava), [Song Ambient](https://github.com/rachitkothadia/song-ambient), [Backlit](https://github.com/VedSoni-dev/backlit) and [AMLL](https://github.com/amll-dev/applemusic-like-lyrics). No upstream code, lyrics, packs or branding were imported.
