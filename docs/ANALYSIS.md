# Analysis (Phase 0; implementation slice)

## Components and owning folders

- `crates/halod/`: single Rust daemon, MPRIS watcher, playback clock, orchestration, palette, packs, configuration, Spicetify manager, and D-Bus service.
- `crates/halo-proto/`: shared `NowPlaying`, `ClockAnchor`, `LyricsDoc`, `Palette`, `Spectrum`, and literal D-Bus contract.
- `crates/halo-lyrics/`: LRC parsing, source resolver, provider adapters and SQLite positive/negative cache.
- `crates/halo-audio/`: future output-monitor capture and in-memory FFT.
- `apps/lyrics-app/`: future normal lyrics window; Tauri choice gated by S1.
- `extensions/gnome/`: GJS presenter for GNOME; S3 must validate shell APIs.
- `presenters/layer-shell/`: GTK4 layer-shell presenter for Tier 2.
- `packs/`: first-party declarative Style Packs.
- `tools/fake-player/`: scripted MPRIS testing tool.
- `site/`: website and gallery, later phase.
- `docs/`: source documents, this analysis and decision log at repository root.

## Gaps and conflicts

1. Project Plan §5 puts colour extraction in the UI; Technical §§2, 4.6 makes it daemon-owned. **Technical wins**; extraction crate and implementation remain S0/Phase 0 open.
2. Technical §4.7 proposes a shared-memory spectrum fallback, but the architectural rule is **D-Bus-only IPC**. Do not implement shared memory; S3 must measure bus performance.
3. Plan says Phase 0 before substantial build; the requested scaffold deliberately precedes gate outcomes. No success claim or technology approval is implied.
4. Clock offsets can be per-track and global (PRD F10), but the D-Bus contract exposes only one `LyricsOffsetMs` property. Storage/merging policy remains undefined.
5. Pack global safety limits, exact provider URLs/rate limits, SVG sanitisation strategy and provider legal terms are not specified precisely enough to finalise.
6. Technical's album palette event follows lyrics resolution, while PRD F6 says palette ready before lyrics appear. Scheduling must be reconciled in Phase 1.
7. Technical §10 names folders, not exact file names; internal files here are minimal implementation choices.

## Assumptions

The clock uses monotonic milliseconds, and provider/cache code is compiled separately from daemon integration. Tokio, Serde, TOML and SQLite bindings are implementation glue; APIs/versions require confirmation. All dependency versions are unpinned. A conservative CSS filter rejects more than the eventual final policy may need. No claim is made about GNOME or provider connectivity.

## Build order

Phase 0 safety and technology gates; then workspace and protocol, clock and its tests, LRC/cache/resolver, manifest validation, fake MPRIS test tool, platform stubs. Phase 1 integrates lyrics MVP; Phase 2 adds packs/site; Phase 3 adds GNOME/PipeWire glow; Phase 4 adds Tier 2 and optional Spicetify; Phase 5 packages and hardens.
