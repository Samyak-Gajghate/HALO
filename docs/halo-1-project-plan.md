# Halo — Project Plan

*Working title (check for name clashes before using it publicly) · Linux-only · Draft v1 · 17 November 2026*

## 1. Summary and decisions

**What we are building.** A Linux desktop companion for music that combines the best ideas of three products: Verci's word-by-word lyrics, Lumn's ambient screen-edge light, and Spicetify's community-extensible customisation.

**Decisions taken in this plan**

- **Linux only.** Ubuntu (GNOME) is the primary target; KDE Plasma and wlroots compositors (Sway, Hyprland) come second.
- **Architecture: v3, adapted for Linux.** One background daemon (the *core*) does the heavy work. Thin front-ends (*presenters*) draw the result. Visual identity is shipped as *Style Packs*.
- **Assemble, don't build from scratch.** The lyric renderer, lyric parsers, MPRIS client, audio capture and colour extraction all come from existing open-source parts (section 5).
- **Player-agnostic.** Anything that speaks MPRIS works: Spotify, browsers, local players. Spotify-specific tweaks are an optional module.
- **Gate-driven.** A two-week validation phase decides the riskiest choices before heavy building starts.

## 2. Scope

**In scope:** synced lyrics (word-level where data exists), ambient edge glow, Style Packs, an optional Spicetify manager, a project website, Linux packaging.

**Out of scope for v1:** Windows and macOS, mobile, lock-screen lyrics, streaming audio itself, a lyrics-editing tool, accounts or cloud sync.

## 3. Research findings that shape the plan

| Finding | Consequence |
|---|---|
| Ubuntu 26.04 LTS (released 23 April 2026) is the first LTS without an Xorg session; GNOME 50 is Wayland-only, XWayland remains. | We must assume Wayland on current Ubuntu. 24.04 users may still have X11. |
| GNOME's compositor (Mutter) does not offer the layer-shell protocol that overlay tools use on KDE and wlroots. | On GNOME the glow is best drawn **inside the shell** as a GNOME Shell extension. Elsewhere a layer-shell overlay works. |
| Tauri's always-on-top is reported broken on Wayland; click-through varies by compositor. | Never rely on a plain toplevel window as an overlay. The lyrics app ships a normal-window mode first. |
| Tauri renders via WebKitGTK, which has known NVIDIA/DMABUF problems and can silently run WebGL on a slow path. | Phase 0 performance gate; the UI stays framework-agnostic so the shell can be swapped for Electron. |
| Spotify's Linux client historically returned a Position of 0 over MPRIS and did not emit Seeked. Later forum replies say Position support was merged, with no date I could confirm. | Build a drift-correcting playback clock and test it against the Spotify builds you use. |
| Spicetify supports the apt (deb) and Flatpak builds of Spotify, not Snap, and needs write access to Spotify's install folder. | The Spicetify manager is a guided, consent-based module, not a silent installer. |
| Spotify removed Audio Features and Audio Analysis for most new third-party apps in November 2024. | Beat-reactive effects use system audio capture (PipeWire), not Spotify data. |
| Word-level lyric data is scarce and its licensing is murky; LRCLIB is line-level. | Lyric sources are pluggable; defaults are limited to sources with clear terms. |

## 4. Platform support tiers

| Tier | Environment | Lyrics window | Glow | Overlay lyrics |
|---|---|---|---|---|
| 1 | Ubuntu 24.04 and 26.04, GNOME (Wayland; X11 on 24.04) | Yes | GNOME Shell extension | Panel line + window |
| 2 | KDE Plasma (Wayland) | Yes | Layer-shell overlay | Layer-shell overlay |
| 2 | Sway, Hyprland | Yes | Layer-shell overlay | Layer-shell overlay |
| 3 | Everything else (XFCE, Cinnamon, X11 sessions) | Yes | Best effort | Best effort |

Tiers describe what we test and fix. Tier 3 gets no promises.

## 5. Build versus reuse

| Layer | Reuse | Notes |
|---|---|---|
| Lyric rendering | AMLL core (word-level, duet lines, fluid background) | **Licence unconfirmed. Audit first.** Original author closed the issue tracker. |
| Lyric parsing | amll-lyric crate, ttml_processor (MIT) | LRC, TTML, QRC, YRC and related formats |
| Lyric data | AMLL TTML DB, LRCLIB (self-hostable) | Word-level and line-level respectively |
| Now playing | mpris-rs (Apache-2.0) or zbus directly | Souvlaki is for publishing your own player, so it is not suitable |
| Audio capture | flexaudio (MIT) or cpal with a monitor device | PipeWire system output; BeSpec shows the FFT approach |
| Colour extraction | colorthief or fast-average-color (MIT) | Run in the UI layer |
| Spotify theming | Spicetify CLI, Marketplace, Default Dynamic theme | Wrap it, never fork it |
| App shell | Tauri 2 (default), Electron (fallback) | Decided by spike S1 |
| Study, don't copy | Ohun, Limusic, Interwave, OSD Lyrics, Paraline, EdgeLight | Check each licence before borrowing code |

**New code we must write:** the core daemon glue, the playback clock, the GNOME Shell extension, the glow shader, the Style Pack format and loader, the Spicetify manager, the website.

## 6. Phases and milestones

Estimates assume one developer working part-time (roughly 15 to 20 hours a week) with AI assistance. They are my planning guesses, not researched figures, and should be re-estimated after Phase 0.

| Phase | Goal | Deliverables | Exit criteria | Est. |
|---|---|---|---|---|
| 0. Validate | Kill the biggest unknowns | Spikes S1 to S6 (section 7) | Written go/no-go for each spike; stack confirmed | 2 weeks |
| 1. Lyrics MVP | Daily-usable lyrics | Core daemon, MPRIS watcher, lyric resolver and cache, lyrics window with AMLL, album-art colours, settings, .deb build | On your machine, synced lyrics appear for at least 80% of a 100-song test set; daemon idle CPU under 2% | 5 to 6 weeks |
| 2. Style Packs and site | Make it shareable | Pack format v1, 6 first-party packs, in-app pack switcher, compatibility checker, landing site and docs | A pack switches live without restart; site live with install steps and honest compatibility table | 3 to 4 weeks |
| 3. Ambient glow (GNOME) | The Lumn-style experience | PipeWire capture, spectrum bus, GNOME Shell extension, per-monitor glow, fullscreen handling, intensity caps | Glow runs smoothly on Ubuntu 24.04 and 26.04 with under 5% extra CPU; reduce-motion respected | 4 to 5 weeks |
| 4. Everywhere else | Reach beyond GNOME | Layer-shell presenter for KDE/Sway/Hyprland, mini overlay lyrics, Spicetify manager | Glow and overlay lyrics work on one KDE and one Sway/Hyprland test setup | 4 to 5 weeks |
| 5. Harden and launch | Ship | Flatpak and .deb packages, extension submission, docs, crash-report opt-in, closed beta with 20 to 50 testers | No known crash on the Tier 1 matrix; beta feedback triaged | 3 to 4 weeks |

**Total: about 21 to 27 weeks (5 to 6 months part-time).**

**Why this order.** Lyrics give the most value for the least risk, so they come first. The GNOME glow is the least certain part, so its feasibility is proven in Phase 0 and only built in Phase 3.

## 7. Phase 0 spikes

| ID | Question | Pass criterion | If it fails |
|---|---|---|---|
| S1 | Does AMLL's lyric view and fluid background run well in Tauri on WebKitGTK? | At least 55 fps on 1080p on your hardware, CPU under 15% while playing | Switch the shell to Electron; keep the UI code unchanged |
| S2 | How reliable is MPRIS timing for the players you use (Spotify deb, Spotify Flatpak, browser)? | Playback clock within 150 ms of audio after seeks and pauses | Add heavier resync logic; mark that player as degraded |
| S3 | Can a GNOME Shell extension draw a click-through, animated edge glow on your Ubuntu version? | Glow draws on all monitors, passes input through, no visible stutter | Fall back to a glow *inside* the Now Playing window only |
| S4 | What share of your own music has word-level and line-level lyrics? | Measured on a 100-song sample, results recorded | Reorder priorities toward line-level polish |
| S5 | What is the licence of AMLL core and every code dependency? | Written licence table | Choose a different renderer or accept copyleft for the whole project |
| S6 | Does PipeWire monitor capture work without a microphone prompt, and what does a Flatpak need? | Capture works; permissions documented | Ship the deb first; Flatpak later |

## 8. Work breakdown

- **Core:** daemon skeleton, D-Bus API, MPRIS watcher, playback clock, lyric resolver and cache, palette service, config, logging.
- **Audio:** PipeWire capture, FFT and band energies, beat envelope, silence detection, power-saving idle mode.
- **Lyrics app:** window shell, AMLL integration, themes, settings, onboarding and compatibility checker.
- **Glow:** shader design, GNOME Shell extension, layer-shell presenter, multi-monitor and scaling handling.
- **Style Packs:** schema, loader, validation, first-party packs, gallery index.
- **Spicetify manager:** detection, guided setup, backup and restore, theme sync.
- **Site and docs:** landing page, demo videos, install guide, compatibility table, privacy statement.
- **Quality:** fake-MPRIS test player, test matrix of VMs, performance budgets in CI.
- **Release:** packaging, signing, extension review, beta programme.

## 9. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| AMLL licence forces copyleft or blocks selling | Medium | High | Spike S5 in week 1; decide the project licence before writing much code |
| Word-level lyric coverage is poor for Western music | High | High | Measure in S4; position the product on line-level quality plus word-level where available |
| Lyric-source terms of service or copyright claims | Medium | High | Clear-terms sources by default; no scraping of commercial providers by default; takedown process |
| GNOME Shell changes break the extension each release | High | Medium | Isolate the extension to a thin renderer; support the last two shell versions; automated smoke test |
| Extension crashes or lags the whole desktop | Medium | High | Hard frame budget; fail-safe disable on repeated errors; thorough testing before release |
| WebKitGTK rendering problems on NVIDIA | Medium | Medium | Document the known environment-variable workarounds; spike S1; Electron fallback |
| Spotify MPRIS timing drift | Medium | Medium | Clock with resync; per-player quirks table; manual offset slider |
| Spicetify manager creates a security weakness | Medium | Medium | Guided, consent-based, reversible; recommend Flatpak where suitable |
| Scope creep | High | Medium | Phase gates; Must/Should/Could list in the PRD |
| Solo-developer burnout or slippage | Medium | Medium | Small releases at each phase end; cut Phase 4 before cutting quality |

## 10. Decisions needed from you

1. **Ubuntu version and session type.** Run `lsb_release -a` and `echo $XDG_SESSION_TYPE`. This decides what S3 tests.
2. **Licensing and money.** Open source, paid, or open-core? This interacts directly with the AMLL licence audit.
3. **Name.** Confirm a final name before any public site.
4. **Spicetify manager.** Keep it (convenience) or drop it (security simplicity)? My default is to keep it as an optional, guided module.
5. **Lyric source policy.** Conservative defaults only, or allow user-enabled community sources with a clear warning?

## 11. Launch checklist

- Test matrix passed (Ubuntu 24.04 and 26.04, one KDE, one Sway or Hyprland).
- Performance budgets met (see Technical Document).
- Licence table complete and attribution screen in the app.
- Privacy statement: no microphone, no audio stored, no telemetry by default.
- Install, uninstall and clean-removal tested, including the extension.
- Website, docs, demo videos and a compatibility table that states limits plainly.

## 12. Verification notes

- **Confirmed in research:** Ubuntu 26.04 release facts, Wayland-only GNOME 50, Tauri's WebKitGTK graphics issues, Spicetify's Snap limitation and permission step, Spotify's 2024 API removals, library capabilities as described in their own READMEs.
- **Not confirmed:** AMLL core's licence; whether current Spotify builds report MPRIS Position correctly; whether the Tauri Wayland always-on-top bug is still open; coverage of word-level lyrics for your music; every effort estimate in this document.
- Treat all third-party project health (activity, maintenance) as something to re-check at the start of Phase 0.
