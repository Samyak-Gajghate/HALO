# Halo — Technical Document

*Working title · Linux-only · Draft v1 · 17 November 2026 · Companion to the Project Plan, Product Requirements Document and Design Document*

This document specifies the architecture and the key algorithms. Items marked **[verify]** rest on my understanding or on sources I could not fully confirm, and are tied to the Phase 0 spikes (S1 to S6) in the Project Plan. Names such as the D-Bus ID are placeholders.

## 1. Goals and constraints

- One core service, several swappable front-ends (presenters).
- Works on Wayland-only desktops (Ubuntu 26.04 / GNOME 50) as well as older sessions.
- Player-agnostic through MPRIS.
- Reuse existing libraries; write only glue, the playback clock, the glow, the pack system and the extension.
- No network listener, no microphone, no audio stored.

## 2. Architecture

```
  Players (Spotify, browsers, local)        PipeWire (system output)
        |  MPRIS over D-Bus                        |
        v                                          v
+----------------------------------------------------------+
|  halod  (Rust, systemd user service)                     |
|   mpris watcher -> playback clock                        |
|   lyrics resolver -> cache (SQLite) -> providers         |
|   audio capture -> FFT -> bands and energy               |
|   palette service (album art)                            |
|   style pack loader, config, spicetify manager           |
|            D-Bus session service (the only IPC)          |
+------+------------------+-------------------+------------+
       |                  |                   |
       v                  v                   v
 Lyrics app         GNOME Shell        Layer-shell overlay
 (Tauri or          extension          (KDE, Sway, Hyprland)
  Electron + web    (glow, panel line)
  UI with AMLL)
```

**Key principle: send anchors, not ticks.** The daemon publishes a *clock anchor* (position, monotonic timestamp, rate, playing flag) and presenters extrapolate locally at their own frame rate. This avoids per-frame IPC and keeps every surface in sync.

### Track-change flow

1. Player emits a property change; the watcher normalises it and publishes `NowPlayingChanged`.
2. The clock re-anchors and publishes `ClockAnchor`.
3. The resolver checks the cache, then queries providers, then publishes `LyricsReady`.
4. The art is fetched and the palette computed; `PaletteChanged` is published.
5. Presenters update from the new state.

## 3. Technology choices

| Concern | Choice | Why | Fallback |
|---|---|---|---|
| Core language | Rust, async runtime | Memory safety, single static binary, matches the Rust crates found (amll-lyric, mpris-rs, flexaudio) | — |
| D-Bus | zbus (or mpris-rs for the MPRIS side) | Pure Rust; mpris-rs is Apache-2.0 | — |
| App shell | Tauri 2 | Small footprint; AMLL's own player and other lyric apps use Tauri | Electron if S1 fails (WebKitGTK performance or NVIDIA problems) |
| Lyric renderer | AMLL core in the web UI | Word-level timing, duets, fluid background | Own renderer using the same data model |
| Lyric parsing | amll-lyric and ttml_processor crates | Cover LRC, TTML, YRC, QRC and related formats | Own parsers for LRC only |
| Audio capture | flexaudio or pipewire bindings | MIT licence; PipeWire support | cpal with a monitor device |
| GNOME glow | GJS extension | Only reliable overlay path on GNOME Wayland | In-window glow only |
| Other glow | gtk4 plus gtk4-layer-shell | Layer-shell works where the compositor supports it | — |
| Palette | Daemon-owned extraction | One source of truth for web UI, extension and overlay | See 4.6 |
| Packs | TOML manifest plus CSS and assets | Human-friendly, safe, no code | — |

## 4. Components

### 4.1 Core daemon (`halod`)

Modules run as independent async tasks that communicate over channels: `mpris`, `clock`, `lyrics`, `audio`, `palette`, `packs`, `config`, `spicetify`, `ipc`. It runs as a systemd user service with D-Bus activation, so presenters can start it on demand **[verify packaging details]**.

### 4.2 MPRIS watcher

MPRIS players appear on the session bus as `org.mpris.MediaPlayer2.<name>`. The watcher tracks all of them and selects the *active* player: the one currently Playing, otherwise the most recently active. It normalises `Metadata` (`xesam:title`, `xesam:artist`, `xesam:album`, `mpris:length`, `mpris:artUrl`, `mpris:trackid`) into one `NowPlaying` record.

A per-player **quirks table** records known deviations. Example: Spotify's Linux client historically reported a Position of 0 and did not emit `Seeked`; forum replies say Position support was later merged, but I could not confirm which builds **[verify with S2]**. A community shim (SpotPRIS2) that rebuilds MPRIS data from Spotify's web API is mentioned in a Spotify forum thread; I have not evaluated it and it is not planned.

### 4.3 Playback clock

The MPRIS spec says Position is read-only, does not emit property-change signals as it advances, and that `Seeked` is emitted when playback is inconsistent with the rate. So the clock must predict, then correct.

```
state: anchor_pos, anchor_mono, rate, playing

predicted(now) = anchor_pos + (now - anchor_mono) * rate   if playing
                 anchor_pos                                otherwise

on track change:  re-anchor to 0 (or to Position if sane)
on play or pause: re-anchor using Position
on Seeked(p):     re-anchor to p
every 2 s while playing:
    reported = read Position
    if player is flagged position_always_zero: skip
    err = reported - predicted(now)
    if abs(err) < 80 ms:          ignore
    elif abs(err) < 250 ms:       slew: adjust anchor by err/4 each poll
    else:                         jump: re-anchor to reported
```

The thresholds are starting values to tune in S2. If a player reports no usable position, the UI offers a manual resync button and the timing offset control (F10). The published anchor includes the user's offset so every surface stays consistent.

### 4.4 Lyrics resolver and cache

**Key:** normalised artist, title, album and duration (matched within about 2 seconds).

**Pipeline**

1. Look up the local cache (SQLite). A hit returns immediately.
2. Query enabled providers in parallel with a short timeout (about 1.5 s). Providers are plugins that implement `fetch(key) -> raw lyrics`.
3. Parse each result into the internal model; score by granularity (word beats line), duration match and source trust.
4. Store the best result; also store misses with a time-to-live (about 24 hours) so failed lookups are not repeated.

**Default providers:** AMLL TTML DB (word-level) and LRCLIB (line-level). Anything that scrapes a commercial service is off by default and carries a warning. Providers must send an identifying User-Agent and respect their published rate limits **[verify each provider's requirements]**.

**Internal model (sketch)**

```
LyricsDoc {
  source, granularity: word | line, language,
  lines: [ Line {
    start_ms, end_ms, text,
    role: main | background, voice: 1 | 2,
    words: [ Word { start_ms, end_ms, text } ] or empty,
    translation: optional text, romanization: optional text
  } ]
}
```

### 4.5 Audio pipeline

- **Capture:** the monitor of the default output sink through PipeWire. Capture runs only while a player is Playing and glow is enabled **[verify S6: stream flags and any permission prompt]**.
- **Processing:** mix to mono, 48 kHz; window of 1024 to 2048 samples with a Hann window; FFT; 8 to 16 logarithmic bands; overall energy with automatic gain so quiet tracks still glow.
- **Output:** `Spectrum` signal at about 30 Hz. Presenters interpolate between updates.
- **Silence:** if level stays very low for about 1.5 s, publish idle so the glow fades.
- **Privacy:** samples live only in memory buffers and are never written or sent.
- **Known limitation:** system-wide capture also hears non-music audio. Mitigation: capture only while an MPRIS player is Playing; a later version could target only the player's stream.

The BeSpec project (MIT) is a useful reference for loopback capture plus FFT.

### 4.6 Palette service

Input: album art (a `file://` path or an `https` URL from `mpris:artUrl`). Limits: image content types only, a size cap (about 5 MB), timeouts, and a small art cache.

Output: the colour roles in the Design Document (3.1), computed in a perceptual space such as OKLCH, with contrast enforcement and a neutral fallback for near-greyscale art. I have not verified a specific Rust extraction crate; Phase 0 should evaluate candidates, with colorthief (JavaScript, MIT) as a reference implementation of the approach.

### 4.7 IPC contract

The session D-Bus is the only interface. There is **no localhost network listener**: a local web socket without authentication can be reached by web pages in the user's browser, so we avoid it. The Tauri backend talks D-Bus and forwards to the web view through Tauri's own channels.

```
<node>
  <interface name='org.example.Halo1.Core'>
    <property name='Version' type='s' access='read'/>
    <property name='GlowEnabled' type='b' access='readwrite'/>
    <property name='ActivePack' type='s' access='readwrite'/>
    <property name='LyricsOffsetMs' type='i' access='readwrite'/>
    <method name='GetNowPlaying'>
      <arg type='a{sv}' direction='out'/>
    </method>
    <method name='GetLyrics'>
      <arg type='s' name='track_key' direction='in'/>
      <arg type='s' name='json' direction='out'/>
    </method>
    <method name='ListPacks'><arg type='as' direction='out'/></method>
    <method name='Doctor'><arg type='a{sv}' direction='out'/></method>
    <signal name='NowPlayingChanged'><arg type='a{sv}'/></signal>
    <signal name='ClockAnchor'>
      <arg type='d' name='position_s'/>
      <arg type='x' name='mono_us'/>
      <arg type='d' name='rate'/>
      <arg type='b' name='playing'/>
    </signal>
    <signal name='LyricsReady'><arg type='s' name='track_key'/></signal>
    <signal name='PaletteChanged'><arg type='a{sv}'/></signal>
    <signal name='Spectrum'>
      <arg type='ad' name='bands'/>
      <arg type='d' name='energy'/>
    </signal>
  </interface>
</node>
```

The `Spectrum` rate (about 30 messages per second, a few hundred bytes each) should be fine on a session bus, but GJS handling cost inside the shell must be measured **[verify in S3]**. If it is too costly, move spectrum to a shared-memory ring buffer and keep only control messages on D-Bus.

### 4.8 Lyrics app

A Tauri 2 shell around a web UI. The UI hosts AMLL for rendering, applies pack CSS and palette variables, and shows the pack switcher, settings and compatibility screen. Rules:

- UI code is framework-agnostic web code so the shell can change to Electron without rewriting it.
- A non-WebGL fallback background is required because WebKitGTK can silently run WebGL on a slow path and can fail outright on some NVIDIA setups. Tauri's own documentation lists the known workarounds (environment variables that disable the DMABUF renderer or NVIDIA explicit sync); ship them only if testing shows the app is affected.
- The shell must never rely on always-on-top or click-through; it is a normal window.

### 4.9 GNOME Shell extension

A GJS extension in the modern ES-module format: a default-exported class extending `Extension` with `enable()` and `disable()`, plus `metadata.json` listing supported `shell-version` values. Extensions are distributed as a zip containing at least `metadata.json` and `extension.js`.

**Responsibilities**

1. Connect to the daemon through a D-Bus proxy generated from the interface XML.
2. Create one glow actor per monitor and add it to the shell's layout manager as chrome, tracked for fullscreen so it hides over fullscreen windows. The actor must be non-reactive so it never captures input. Confirm exact options against GNOME 46 and 50 sources **[verify in S3]**.
3. Draw the glow with one of two techniques, chosen in S3: (A) CSS box-shadow or gradient on a styled widget, cheap but limited; (B) a Clutter shader effect, flexible. The existing Shader Effects extension, whose listing targets GNOME 50 and 51, shows GPU shader effects can be applied from an extension.
4. Optional top-bar label showing the current lyric line.
5. Rebuild actors on monitor changes; follow reduce-motion and the user's glow settings.

**Hard rules (from extension review practice)**

- Create everything in `enable()` and destroy and null it in `disable()`; disconnect every signal. Reviewers flag missing cleanup.
- Avoid heavy work in the shell process. All audio and parsing stays in the daemon.
- Fail safe: after repeated errors the extension disables itself and the app shows a notice.
- By default extensions load in the normal user session, so the glow does not appear on the lock screen. Other session modes need justification at review.
- Support the last two GNOME versions at any time; add a smoke test per release.

### 4.10 Layer-shell overlay (Tier 2)

A small Rust GTK4 program using gtk4-layer-shell: full-output surface on the overlay or top layer, anchored to all edges, no keyboard focus, an empty input region so clicks pass through, and exclusive zone ignored so it does not move windows. One surface per output. Compositor support is expected on KDE Plasma and wlroots-based compositors **[verify per compositor]**. It subscribes to the same D-Bus signals as the extension and renders the same glow parameters.

### 4.11 Style Pack format

A pack is a zip with the extension `.halopack` containing `pack.toml`, CSS, and images or fonts.

```
schema = 1
id = 'aurora'
name = 'Aurora'
version = '1.0.0'
author = 'Example Author'
license = 'CC-BY-4.0'

[lyrics]
css = 'lyrics.css'
font = 'system'
active_scale = 1.0
dim_opacity = 0.4
word_fill = 'sweep'

[colors]
accent_source = 'vibrant'
min_text_contrast = 4.5

[glow]
edges = ['top', 'bottom', 'left', 'right']
thickness = 0.03
core = 0.6
halo = 0.4
audio_mapping = 'energy'
idle = 'fade'

[spotify]
spicetify_theme = 'Default'
color_scheme = 'dynamic'
```

**Validation and safety**

- Allowed file types only: toml, css, png, webp, svg (sanitised), woff2. Size cap about 5 MB.
- No scripts of any kind. CSS is sanitised: no remote URLs, no imports from outside the pack.
- Every numeric value is clamped to global safety limits (maximum glow brightness, minimum text contrast, maximum pulse rate).
- Packs load from `~/.local/share/halo/packs/` and are applied live by sending the resolved parameters to presenters.
- Distribution: a Git repository index, in the same spirit as Spicetify's marketplace; the website gallery is built from it.

### 4.12 Spicetify manager (optional module)

Spicetify's own documentation says: Snap builds cannot be modified; the deb build lives in `/usr/share/spotify`; Flatpak builds live under the Flatpak app directory; and Spicetify needs write access to Spotify's folder, which its docs achieve with a world-writable permission change.

**Flow**

1. Detect the install type (deb, Flatpak, Snap) and the Spotify version.
2. Snap: stop and explain how to switch to the deb or Flatpak build.
3. Explain what will change, mention that modifying the client may conflict with Spotify's terms, and ask for consent.
4. Grant the invoking user access through a polkit-authorised helper. My proposal is a narrow ACL for that user instead of a world-writable folder **[verify that it works with Spicetify on each install type]**.
5. Run `spicetify backup apply` with the pack's theme and colour scheme.
6. Watch for Spotify updates and offer to re-apply. Provide a one-click restore and include restore in uninstall.

## 5. Storage and configuration

| Item | Location (XDG) | Notes |
|---|---|---|
| Config | `~/.config/halo/config.toml` | Editable, validated on load |
| Lyrics cache and misses | `~/.cache/halo/lyrics.sqlite` | Can be cleared in settings |
| Art cache | `~/.cache/halo/art/` | Size-limited |
| Packs | `~/.local/share/halo/packs/` | User-installed |
| Logs | journald | No log file by default |

## 6. Security and privacy

- **Threat model:** other local processes of the same user can reach the session bus, so privileged actions (Spicetify changes) need an explicit UI confirmation and polkit; packs are untrusted input.
- **Network egress:** only configured lyric providers and album-art hosts; short timeouts; response size limits; no arbitrary URL from pack content.
- **Data sent out:** lyric lookups send artist, title, album and duration to the chosen providers. This is disclosed in settings and on the site; a cache-only mode disables lookups.
- **Microphone:** never opened. Audio is read from the output monitor only, and only while enabled.
- **Updates:** signed packages from the project's repository or Flathub; no self-updating binaries.

## 7. Performance budgets (to validate)

| Measure | Target |
|---|---|
| Daemon, nothing playing | under 0.5% of one core, under 40 MB |
| Daemon, playing with glow | under 3% of one core, under 80 MB |
| Lyrics window | 60 fps at 1080p on integrated graphics; under 15% CPU while playing |
| GNOME glow | No dropped compositor frames at 60 Hz; budget set after S3 |
| Cached lyrics | Visible within 2 s of a track change |

These are my proposals, not researched standards.

## 8. Packaging and distribution

- **.deb** (first release): daemon, app, systemd user unit, desktop entry. Primary Ubuntu path.
- **Flatpak** (later): needs sandbox permissions to read other players on the session bus and to reach PipeWire **[verify the exact permissions with S6]**. The sandboxed app cannot install a host GNOME extension, so the extension is distributed through the GNOME Extensions website; the app can guide installation **[verify whether the shell's extension-management D-Bus API offers a remote-install call]**.
- **GNOME extension:** its own zip, reviewed by the extensions site.
- Everything uninstalls cleanly, including the extension and Spicetify changes.

## 9. Testing

| Layer | Approach |
|---|---|
| Unit | Parsers (golden files), clock algorithm, palette contrast rules, pack validation |
| Integration | A fake MPRIS player that emits scripted events, including Position always 0, late Seeked, and rapid track skips |
| Audio | Synthetic tones and silence through a virtual sink; assert band energies and idle detection |
| Visual | Screenshot tests of lyric states and 20 varied album covers |
| End to end | VMs: Ubuntu 24.04 (X11 and Wayland), Ubuntu 26.04 (Wayland), a KDE Plasma image, a Sway or Hyprland image |
| Extension | Smoke test in a nested or dev-kit GNOME Shell session (the launch flags have changed across versions) **[verify]** |
| Soak | Eight-hour playback run watching memory and CPU |

## 10. Repository and CI

```
halo/
  crates/halod/            core daemon
  crates/halo-lyrics/      resolver, providers, parsers glue
  crates/halo-audio/       capture and FFT
  crates/halo-proto/       shared types and D-Bus definitions
  apps/lyrics-app/         Tauri shell plus web UI
  extensions/gnome/        GJS extension
  presenters/layer-shell/  Rust GTK4 overlay
  packs/                   first-party Style Packs
  site/                    website
  tools/fake-player/       test player
  docs/
```

CI runs format, lint, unit and integration tests, builds the .deb, and runs the VM matrix nightly. A `halo doctor` command prints the same report as the in-app compatibility screen, which makes bug reports reproducible.

## 11. Licensing plan

Decide after spike S5. Working proposal: if AMLL core or any other copyleft dependency forces it, license the app and daemon GPL-3.0-or-later; license the GNOME extension GPL-2.0-or-later, since a package-manager comment citing the extension review rules points to that requirement **[verify against the official guidelines]**. Keep a machine-readable third-party licence table and an in-app attribution screen. This is not legal advice.

## 12. Technical risks mapped to spikes

| Risk | Spike | Fallback |
|---|---|---|
| WebKitGTK performance or NVIDIA failure | S1 | Electron shell |
| MPRIS timing unreliable | S2 | Resync controls, degraded mode |
| GNOME glow not feasible or too costly | S3 | In-window glow only |
| Word-level coverage poor | S4 | Line-level polish |
| Licence conflict | S5 | Alternative renderer or copyleft project |
| Audio capture prompts or Flatpak limits | S6 | .deb first |

## 13. Open technical questions

1. Which Ubuntu release and session do you run? (decides S3 on your machine)
2. Is a Rust palette crate good enough, or should extraction run in the web UI and be sent back?
3. Is D-Bus fast enough for the spectrum signal inside the shell, or is shared memory needed?
4. Which current Spotify builds report MPRIS Position correctly?
5. Does the ACL approach for Spicetify work across install types?

## 14. Verification notes

**Confirmed in research:** MPRIS Position and Seeked semantics; Spotify's historical Position problem and a later forum statement that it was merged; Tauri's WebKitGTK graphics caveats and their documented workarounds; Spicetify's install types, Snap limitation and permission step; GNOME extension structure and review expectations as shown in the official extension guides and review pages; Ubuntu 26.04's Wayland-only GNOME 50.

**Not confirmed:** AMLL core licence; the exact GNOME Shell API options for non-interactive chrome in versions 46 and 50; layer-shell support per compositor; PipeWire capture flags and Flatpak permissions; any Rust palette crate; all performance targets and thresholds.
