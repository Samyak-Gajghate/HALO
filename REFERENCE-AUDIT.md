# Halo preview 8 · feature review

The comparison uses public product pages, demos and open-source documentation. Halo implements its own effects for Linux. Visual matches, paid builds and the behaviour of other operating systems have not been verified.

## [Verci](https://www.verci.xyz/)

| Reference | Halo implementation |
|---|---|
| Ship, Fisheye | Drift, Lens |
| Visual, Fisheye Visual | Symbols, Prism Lens |
| Codestyle and visual variant | Terminal, Glyph Code |
| Branches, Web, Constellation | Branches, Web, Star chart |
| Messages, transactions, walking map, notifications | Messages, Ledger, Bay walk, Alerts |
| Personalisation | Playback source checklist, pinned layouts, seven font choices, size, colours, offsets, keep awake, silent preview |
| Screen presentation | Full screen, mini player and optional GNOME captions and top-bar lyrics |

The layouts approximate the public demos. Symbol mapping and the illustrative map are local designs. Enhanced LRC and timed TTML spans enable word timing. Halo uses the [AMLL database](https://github.com/amll-dev/amll-ttml-db) by Spotify ID when explicitly enabled. A live provider check returned 59 lines, 523 timed units and 59 lines each of translation and pronunciation. The app also offers preview tracks, arrow navigation, favourites and a GNOME menu. Line-only lyrics cannot recover true vocal timing. Missing features include universal word coverage and native lock-screen integrations.

## [Lumn](https://www.trylumn.xyz/) and [developer notes](https://www.reddit.com/r/macapps/comments/1vdmwrf/lumn_ambient_lighting_music_sync_for_your_mac/)

Halo provides album-derived or manual edge colours, width, intensity, beat response, display selection, idle and still modes, moving artwork, transport, relative jumps, volume where supported and keep awake. The GTK renderer works independently of the optional desktop extension. Display selection depends on monitor ordering. Five original patterns share the same timed colours and intensities between the Halo window and desktop. A virtual GNOME 46 test showed different screen edges responding to 93 Hz and 12 kHz signals, fading to the wallpaper on silence. A click through the lighting opened the Halo menu. Options include dimming on pause, following a focused display and showing light over fullscreen windows. Physical multi-monitor behaviour and fullscreen suppression need validation. No system lock-screen controls or automatic updater.

## [Spicetify](https://spicetify.app/), [Marketplace](https://github.com/spicetify/marketplace) and [Lyrics Plus](https://github.com/spicetify/cli/tree/main/CustomApps/lyrics-plus)

Halo supports local theme and scheme selection, cover palettes, app and extension toggles, an original Tide playback ribbon, isolated test builds, confirmed installation and original-file restoration. The manager calls [Spicetify's official CLI](https://spicetify.app/docs/cli/commands) in a private profile. Marketplace and Lyrics Plus can be included when installed. This keeps normal CLI preferences separate. It does not reproduce the complete Marketplace catalog, snippet editor, hot reload or all provider features.

The local test used copies of Spotify 1.3.4.258 resources with Spicetify 2.45.3 and 2.46.7. Both built Nautilus with Marketplace, Lyrics Plus and Bookmark, reapplied Afterdrive and restored matching content. The installed CLI also built Tide. The offline run used the CLI's bundled CSS map after a network warning. Tests compared the installed app tree and configuration before and after. They did not start Spotify, verify the rendered Spotify window, grant permissions or modify the installed client. Flatpak and upgrades between actual Spotify releases still need field testing.

## Timing tools

The [Better Lyrics Composer project](https://github.com/better-lyrics/composer) and [AMLL timing tool](https://legacy-tool.amll.dev/) informed the tap workflow. Halo uses its own GTK editor and the active Linux playback clock. It offers per-word and per-line taps, a moving strip, undo, enhanced LRC export and confirmed local import. It does not infer vocal timing from the beat. It does not include a pitch editor or a spectrogram.

## Reproducible checks

- Run `dbus-run-session -- /usr/bin/python3 tools/test-clock.py` after building the workspace. The scripted player reports zero through a seek, pause and resume before returning a positive position.
- Run `/usr/bin/python3 tools/test-timing.py` for LRC serialization and invalid taps. The GTK window test also sends timing edits through the real daemon.

- `node tools/test-tide.cjs` exercises the visual ribbon against a simulated playback clock. Run `tools/test-manager.py` under Xvfb and D-Bus to test the manager's confirmation and cancellation.
- `/usr/bin/python3 tools/test-spice.py` requires a compatible local Spicetify installation with Bookmark, readable Spotify archives and Spotify closed. It uses temporary copies. The CLI may contact GitHub to fetch a CSS map.

- For an optional online check, run `cargo run -p halo-lyrics --example check_amll -- spotify:track:0096wJntoqxtkmSXMn55Pr`. It requests that public track ID and verifies an in-memory cache hit. No text is printed.
- Build the analysis helper with `cargo build -p halo-audio --example preview`, then run `/usr/bin/python3 tools/render-sync.py /tmp/halo-demo.mp4 --lyrics` to render the karaoke preview. The original words have authored cue times. The instrumental track drives scene motion independently.

- Run the Rust workspace tests and Clippy. The suite includes audio analysis, clock, parsing and service checks.
- Run tools/test-motion.py and tools/test-kinetic.py with system Python. These exercise six scenes and thirteen kinetic canvases. The latter accepts HALO_KINETIC_SHEET for a PNG contact sheet.
- Run tools/test-window.py under Xvfb and a separate D-Bus session. It simulates playback and checks GTK state transitions.
- Run tools/test-rhythm.py in a private D-Bus session with PipeWire, WirePlumber, pipewire-pulse and PulseAudio utilities available. The test generates twelve hits on a virtual audio output. The observed tempo was 120 BPM. This checks the capture pipeline on a regular pulse. Accuracy on arbitrary songs and end-to-end display latency remain unmeasured.
- tools/render-sync.py generates the original preview soundtrack and uses the Rust analyser and Cairo scenes to produce an offline video. This is separate from the silent in-app demo.
