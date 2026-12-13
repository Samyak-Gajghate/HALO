# Acceptance record · December 12, 2026

Local engineering preview 8. See [feature review](REFERENCE-AUDIT.md). The four planning documents remain the requirements baseline.

| Area | Evidence and remaining work |
|---|---|
| F1–F3 | Simulated MPRIS, LRC, enhanced words, pause, seek, player reconnect and SQLite reload tested. Scripted zero readings, explicit seeks, manual alignment, positive recovery and tap-to-sync import tested. Real Spotify and browser drift, 100-song accuracy, and broad provider coverage are outstanding. Automatic TTML was checked with one public Spotify ID. |
| F4–F6 | GTK window, saved size, F11, local art and RGB palette. Desktop controls placement. No AMLL/Tauri benchmark, palette-before-lyrics guarantee or twenty-cover visual review. |
| F7, F11 | FFT, rhythm and private PipeWire output tested on generated kicks. GNOME 46 on a virtual X11 desktop showed stronger lower-edge light for 93 Hz, stronger upper-edge light for 12 kHz and zero sources on silence with synthetic monitor input. A click through the lighting opened the panel menu with Firefly pinned. Tested five patterns, reduced motion, transparent centre and frame encoding. Physical displays, real player latency, fullscreen suppression and GTK layer-shell need testing. GTK mini player tested. |
| F8–F10 | Six installable gallery styles, switching, player information, offsets and removal controls. Spicetify status and colour scheme export available. No arbitrary CSS or font loading. |
| F12 | Opt-in manager tested on disposable client copies. Themes, extensions, apps, backups, reapply, mismatch protection and restore verified. Live Spotify visuals, Flatpak and privileged setup remain unverified. No permission changes. |
| F13–F16 | GTK preferences and first-run panel, local gallery, doctor and F11. Embedded translation and pronunciation tested. No hosted gallery or full CLI controls. |
| Release | Local Ubuntu build only. No public licence selection, provider rights audit, extension review, signed repositories, Flatpak, performance certification, accessibility matrix, 20–50 person beta or public deployment. |

Rust dependency declarations are inventoried in DEPENDENCIES.tsv. This is metadata, not a completed licensing review. GTK, PyGObject, PulseAudio tools and desktop services are provided separately by the OS. No project licence has been assigned.
