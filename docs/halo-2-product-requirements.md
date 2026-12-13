# Halo — Product Requirements Document

*Working title · Linux-only · Draft v1 · 17 November 2026 · Companion to the Project Plan, Design Document and Technical Document*

## 1. Vision and problem

**Vision.** Make listening to music on a Linux desktop feel as polished as it does on a Mac, and make that look yours.

**The problem.** Linux users who care about how their desktop feels today have to stitch things together:

- Spicetify customises Spotify's own window, but it patches the client, needs write access to Spotify's install folder, does not support the Snap build, and can need reapplying after Spotify updates.
- Lyric overlays exist, but most are line-level, Windows-only, or rough around the edges.
- Ambient, music-reactive screen lighting of the kind Lumn offers is a macOS product. The Linux options I found are small, early projects.
- Ubuntu's current LTS (26.04) is Wayland-only, which makes classic always-on-top overlays unreliable on GNOME.

**The product.** Halo is a background service plus lightweight front-ends that read what is playing on *any* MPRIS-compatible player and turns it into three things: beautiful synced lyrics, ambient edge lighting, and one-click visual themes (Style Packs) that tie the two together.

## 2. Target users

| Persona | Who they are | What they want | Platform |
|---|---|---|---|
| **Rin, the customiser** | Linux enthusiast who shares screenshots and dotfiles | A desktop that looks distinctive; packs they can tweak and share | GNOME, KDE, Hyprland |
| **Sam, the everyday listener** | Ubuntu user, Spotify or YouTube Music in a browser | Lyrics that just work, no terminal | Ubuntu GNOME |
| **Kai, the singer-along** | Uses lyrics to learn or sing songs | Accurate timing, word highlighting, romanisation or translation lines where data exists | Any |

Primary persona for v1: **Sam**, with Rin as the early-adopter and word-of-mouth driver.

## 3. Competitive landscape and positioning

| Product | Strength | Gap for our users |
|---|---|---|
| Spicetify | Huge community, themes, extensions, custom apps | Patches Spotify only; fragile across updates; no ambient light; Snap unsupported |
| Verci | Word-by-word lyrics, many styles, clear status checks | macOS only |
| Lumn | Ambient light that follows album colour and beat, system-audio based | macOS only |
| OSD Lyrics, Ohun, FrontLine Lyrics | Lyric display on Linux | Mostly line-level; limited styling; no glow |
| AMLL Player | Apple Music-style lyric rendering | Standalone player focus; no ambient layer; maintenance capacity limited |
| Hypercolor, EdgeLight, Paraline | Music-reactive lighting ideas | Early-stage, different goals, not a lyrics product |

**Positioning statement.** For Linux desktop users who want their music to look as good as it sounds, Halo is a player-agnostic lyrics-and-ambience companion that works on today's Wayland desktops, unlike Spicetify (Spotify-only patching) or the macOS-only Verci and Lumn.

**Differentiators (USPs)**

1. **Style Packs** that coordinate lyrics look, glow and (optionally) the Spotify theme from the same album colours.
2. **Wayland-first** design: a GNOME Shell extension for the glow, layer-shell overlays on KDE and wlroots.
3. **Any player**, not just Spotify.
4. **No client patching required** for the core experience.
5. **Honest compatibility checker** that tells you exactly why something is not working.

I have not exhaustively searched for other competitors; this table reflects what I found.

## 4. Product principles

1. **Works without setup.** Sam should see lyrics within five minutes of installing.
2. **Never surprise the desktop.** No stolen focus, no input blocking, no flicker, easy off switch.
3. **Local and private.** No microphone use, no audio stored, no accounts, no telemetry by default.
4. **Degrade gracefully.** If word-level lyrics, glow or a compositor feature is missing, fall back and say so.
5. **Extensible by data, not code.** Community content is data and CSS, so sharing it is safe.

## 5. Features and priorities

Priority key: **M** Must (v1), **S** Should (v1 if time allows), **C** Could (later), **W** Won't (not planned).

| ID | Feature | Pri | Acceptance criteria |
|---|---|---|---|
| F1 | Now-playing detection for any MPRIS player | M | Title, artist, album, art and play state update within 500 ms of a change; works for Spotify and one browser |
| F2 | Synced line-level lyrics | M | Correct line highlighted within 250 ms of the audio on a 100-song test set |
| F3 | Word-level lyrics where data exists | M | Words highlight in time; automatic fallback to line mode with a visible indicator |
| F4 | Lyrics window (normal window) | M | Resizable; works on every Tier 1 and 2 compositor; remembers size and position |
| F5 | Full-screen Now Playing mode | S | One key toggles; art, lyrics and glow-style background fill the screen |
| F6 | Album-art colour palette | M | Palette ready before the lyrics appear; readable contrast guaranteed |
| F7 | Ambient edge glow | M | Follows palette and audio energy; click-through; respects reduce-motion; pause when silent |
| F8 | Style Packs | M | Install, switch and remove without restart; invalid packs rejected with a clear message |
| F9 | Compatibility checker | M | Shows player status, lyric source status, glow status and session type, with fix hints |
| F10 | Lyric timing offset | M | Per-track and global offset in 50 ms steps |
| F11 | Mini overlay lyrics (current line) | S | GNOME panel line; layer-shell overlay on KDE and wlroots |
| F12 | Spicetify manager | S | Detects Spotify install type; refuses Snap with guidance; backup, apply and restore; explicit consent for privilege steps |
| F13 | Settings and onboarding | M | First-run tour under 60 seconds; all features can be switched off |
| F14 | Pack gallery on the website | S | Browse, preview and copy an install link for each pack |
| F15 | Translation and romanisation lines | C | Shown when the lyric source provides them |
| F16 | Keyboard shortcuts and CLI control | C | Toggle glow, lyrics and pack from the terminal |
| F17 | Lock-screen lyrics | W | Not feasible on Linux desktops in a supported way (my understanding; not exhaustively verified) |
| F18 | Windows and macOS builds | W | Out of scope |

## 6. Key user journeys

**J1 First run (Sam).** Install package, launch, see a compatibility screen with green ticks, play a song in Spotify, lyrics appear in a window within a few seconds. A prompt offers to enable the glow.

**J2 Change the look (Rin).** Open the pack switcher, hover a pack to preview it live, click to apply. Lyrics style, glow and (if enabled) the Spotify theme change together.

**J3 Something is wrong.** No lyrics appear. The compatibility screen shows, for example, that the player reports no position or that no source has the song, and offers a timing offset or an alternative source.

**J4 Share a pack.** Rin edits a pack's manifest and CSS, tests it locally, and submits it to the gallery repository.

## 7. Platform support

See the Project Plan for the tiers. In short: Ubuntu GNOME is Tier 1 (24.04 and 26.04); KDE Plasma, Sway and Hyprland are Tier 2. The product must state on its site exactly which features work on which tier.

## 8. Non-functional requirements

| Area | Requirement (proposed targets, to be validated) |
|---|---|
| Performance | Daemon idle CPU under 2% and memory under 80 MB; lyrics window at 60 fps on integrated graphics at 1080p; glow adds under 5% average CPU |
| Startup | Lyrics visible within 2 seconds of a track change when cached, within 5 seconds otherwise |
| Reliability | No crash on player disconnect, network loss or malformed lyric files; the GNOME extension must never destabilise the shell |
| Privacy | No microphone access; system output is analysed in memory and discarded; no telemetry unless the user opts in |
| Accessibility | Reduce-motion mode; no flashing faster than three times per second; high-contrast lyric option; settings usable by keyboard and screen reader |
| Localisation | English first; interface text externalised for translation |
| Uninstall | Complete removal, including extension and Spicetify changes, in one step |

## 9. Legal, licensing and content considerations

This section is not legal advice.

- **Lyrics are copyrighted.** Default sources are limited to those with clear terms (LRCLIB; the AMLL TTML DB, whose contributor-written parts are CC0 and whose imported data follows original providers' terms). Store lyrics only as a local cache. Provide a way to remove content.
- **Unofficial lyric providers** (for example, libraries that scrape commercial services) carry terms-of-service and copyright risk. Not enabled by default; any opt-in carries a warning.
- **Open-source licences.** AMLL core's licence is unconfirmed; some related AMLL tools are GPL-3.0. Using copyleft code may require the whole product to be open source under a compatible licence. Decide before heavy development.
- **GNOME extensions.** A package-manager comment citing the extension review rules suggests extensions must be GPL-compatible. This reinforces choosing a GPL-compatible licence for the extension part. Verify against the official review guidelines.
- **Spotify.** Halo does not modify Spotify unless the user enables the Spicetify manager. Modifying a client may conflict with Spotify's terms; the manager must say so plainly.
- **Brand.** Do not use Spotify, Verci, Lumn or Spicetify names or logos in ways that suggest endorsement.

## 10. Business model options (decision pending)

| Option | Pros | Cons |
|---|---|---|
| Free and open source | Fits Linux culture; copyleft dependencies are no problem; contributors | No direct revenue |
| Open core with paid Pro packs | Revenue; keeps the base free | Needs a licence that allows it; AMLL licence may block |
| Paid one-time licence (as Verci and Lumn do on macOS) | Simple | Unusual on Linux; incompatible with copyleft reuse; friction |
| Donations and sponsorship | Low friction | Unpredictable |

**Recommendation (low confidence, pending the licence audit):** free and open source, with donations and optional paid Style Pack bundles only if the licences allow.

## 11. Success metrics (proposed)

| Metric | Target for first public release |
|---|---|
| Activation: share of installs that show lyrics within 5 minutes | At least 70% of beta testers |
| Lyric hit rate on testers' own libraries | At least 80% with any synced lyrics |
| Crash-free sessions | At least 99.5% |
| Support load | Fewer than one repeat support question per ten installs, after the compatibility checker ships |
| Pack ecosystem | At least 6 first-party and 5 community packs within three months |

These targets are my proposals, not benchmarks from research.

## 12. Release criteria

1. All **M** features meet their acceptance criteria on the Tier 1 matrix.
2. Performance and accessibility targets met.
3. Licence audit complete, attribution screen present.
4. Privacy statement published and true.
5. Closed beta of 20 to 50 users completed with no open critical bugs.

## 13. Assumptions and open questions

**Assumptions:** users run a recent MPRIS-capable player; PipeWire is present (default on current Ubuntu); users accept installing a GNOME extension for the glow.

**Open questions:** final name; licence and monetisation; whether the Spicetify manager ships in v1; policy on opt-in community lyric sources; which Ubuntu version and session you use.

## 14. Verification notes

Confirmed in research: competitor capabilities as described on their own pages and READMEs; Spicetify's Snap limitation; Ubuntu 26.04's Wayland-only status. Not confirmed: any licence not named above; coverage of word-level lyrics for Western music; every target figure in sections 8 and 11, which are proposals to be tested.
