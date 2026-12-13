# Halo — Design Document

*Working title · Linux-only · Draft v1 · 17 November 2026 · Companion to the Project Plan, Product Requirements Document and Technical Document*

All numeric values below (sizes, durations, opacities) are **starting points to tune by testing on real screens**, not researched standards. Where I cite an accessibility rule from general knowledge, it is marked *verify*.

## 1. Design goals

1. **Make the music the hero.** Lyrics and light support the song, never fight for attention.
2. **Feel native.** Respect the desktop: light and dark mode, reduced motion, GNOME conventions.
3. **Be calm by default, expressive by choice.** Defaults are tasteful; Style Packs turn the dial up.
4. **Fail visibly and kindly.** When something does not work, say what and why.
5. **One look, three surfaces.** Lyrics, glow and Spotify theme share one palette and one motion language.

## 2. Surfaces

| Surface | Purpose | Where it lives | Tier |
|---|---|---|---|
| Lyrics window | Main reading and singing view | Normal app window | All |
| Full-screen Now Playing | Immersive view for parties and ambience | App window, fullscreen | All |
| Glow | Ambient light along screen edges | GNOME Shell extension; layer-shell overlay on KDE and wlroots | 1, 2 |
| Panel line | Current lyric line in the top bar | GNOME Shell extension | 1 |
| Mini overlay | Floating current line | Layer-shell overlay | 2 |
| Pack switcher | Browse and apply Style Packs | In the app | All |
| Compatibility screen | Explain what works and why | In the app, first run | All |
| Settings | Features, offsets, sources, privacy | In the app | All |
| Website | Download, docs, gallery | Web | — |

## 3. Visual language

### 3.1 Colour roles

Every view derives its colours from the album art through the same roles, so packs can restyle consistently.

| Role | Meaning | Rule |
|---|---|---|
| `bg` | Backdrop | Darkened or blurred art colour; never pure black unless a pack asks |
| `surface` | Cards, panels | `bg` lifted slightly |
| `accent` | Main vibrant colour | Most saturated swatch that passes contrast checks |
| `accent-soft` | Secondary colour | Muted swatch or tint of `accent` |
| `text-active` | Current lyric | Must reach at least 4.5:1 contrast on `bg` (*verify*: WCAG AA for body text) |
| `text-dim` | Past and upcoming lyrics | At least 3:1 on `bg` |
| `glow-core`, `glow-halo` | Inner and outer light colours | From `accent` and `accent-soft`, saturation capped |

**Palette safety.** If the art is near-greyscale, fall back to a neutral cool-white accent. If every swatch fails contrast, lighten or darken `bg` instead of dimming text.

### 3.2 Typography

- **Lyrics:** one large, high-legibility sans-serif; default to a system font so nothing needs bundling. Packs may name a bundled font.
- **Scale (starting point):** active line about 2.2 times the UI body size on a window, with fluid sizing based on window width. Past and upcoming lines about 0.85 of the active line.
- **UI text:** the system interface font, following the desktop's font settings.
- **Right-to-left and CJK:** lyric layout must support right-to-left scripts and vertical rhythm for CJK; test with real samples.

### 3.3 Shape, spacing, depth

Rounded corners at one consistent radius; an 8-pixel spacing grid; depth from translucency and blur on `surface`, not heavy shadows. Settings screens follow GNOME's list-and-group patterns so they feel at home on Ubuntu.

### 3.4 Motion tokens

| Token | Value (start) | Use |
|---|---|---|
| `ease-line` | 380 ms, ease-out | Line change |
| `ease-word` | continuous sweep matched to word duration | Word fill |
| `ease-art` | 600 ms cross-fade | Album art and palette change |
| `glow-attack` | 60 ms | Glow rising with audio energy |
| `glow-release` | 400 ms | Glow falling |
| `reduce-motion` | Replaces movement with fades; stops pulsing | System or in-app setting |

## 4. Lyrics design

### 4.1 Line states

| State | Look |
|---|---|
| Active | Full size, `text-active`, word-fill sweep when word timing exists |
| Just sung | Dims to `text-dim` over `ease-line` |
| Upcoming | `text-dim`, slightly smaller; the next line is a touch brighter as a cue |
| Far lines | Lower opacity and optional soft blur (0 to 2 px); blur off in reduce-motion |

The active line stays near the vertical centre (about 40% from the top) and the list scrolls smoothly.

### 4.2 Special cases

- **Duets and background vocals:** alternate alignment (left and right), and show background vocals smaller and dimmer.
- **Instrumental gaps:** after about 4 seconds of silence show a three-dot breathing indicator that counts down to the next line.
- **Line-level fallback:** if only line timing exists, highlight the whole line and show a small *Line sync* badge so users know why words are not filling.
- **Translation or romanisation:** shown beneath the original line, dimmer and smaller, toggleable.
- **Long lines:** wrap, never truncate; keep the line centred as a block.
- **No lyrics:** show the song art and a friendly message with options: adjust source, search again, or hide.

## 5. Glow design

### 5.1 Anatomy

- **Placement:** light enters from the screen edges, strongest at the edges, fading inward. Default is all four edges; a pack may choose bottom only, sides only, or corners.
- **Thickness (start):** about 3% of the shorter screen side, adjustable from 1% to 8%.
- **Layers:** a bright thin *core* hugging the edge and a wide soft *halo*.
- **Colour:** `glow-core` and `glow-halo` from the palette, with a slow drift between `accent` and `accent-soft`.
- **Audio response:** brightness follows overall energy; optional per-edge variation follows frequency bands (bass lower or left, treble upper or right). Pulses are smoothed with `glow-attack` and `glow-release`.
- **Idle:** when music is paused or silent, the glow fades to a very low ambient level or off, as the user prefers.

### 5.2 Behaviour rules

- **Never intercept input.** Clicks, drags and hover pass through.
- **Respect fullscreen.** Hide for fullscreen video and games by default; user can override.
- **Multi-monitor:** one glow per monitor; option to light only the active monitor.
- **Intensity cap:** a global maximum brightness and a Comfort mode that lowers contrast and motion.
- **Photosensitivity:** avoid sudden full-brightness flashes. Limit large bright pulses to at most three per second (*verify*: WCAG 2.3.1 general flash threshold) and smooth transitions so it cannot strobe.
- **Battery:** a power-saver rule that lowers frame rate on battery.

## 6. Screens and wireframes

### 6.1 Lyrics window

```
+--------------------------------------------------+
|  [art]  Song title                  [pack] [gear]|
|         Artist - Album                           |
|--------------------------------------------------|
|                                                  |
|        previous line, dimmed                     |
|                                                  |
|     CURRENT LINE WITH WORD-BY-WORD FILL          |
|                                                  |
|        next line, a little brighter              |
|        later line, dimmer                        |
|                                                  |
|--------------------------------------------------|
|  0:42 ====o--------------- 3:18   [-] 0ms [+]    |
+--------------------------------------------------+
```

The bottom bar shows progress and the timing offset. The window background is the blurred, palette-tinted album art.

### 6.2 Compatibility screen (first run and Help)

```
+--------------------------------------------------+
|  Is everything working?                          |
|--------------------------------------------------|
|  [ok]  Player found: Spotify (deb)               |
|  [ok]  Playback position: reported accurately    |
|  [ok]  Lyrics source: reachable                  |
|  [!!]  Glow: GNOME extension not installed       |
|         -> [Install extension]                   |
|  [i]   Session: Wayland (GNOME 50)               |
|  [!!]  Spotify theming: Snap build, unsupported  |
|         -> [How to switch to the deb build]      |
+--------------------------------------------------+
```

Every warning has one clear action. Technical detail sits behind a *Details* link.

### 6.3 Pack switcher

```
+--------------------------------------------------+
|  Style Packs                      [Install file] |
|--------------------------------------------------|
|  [ preview ]  [ preview ]  [ preview ]           |
|   Aurora       Neon Night    Paper                |
|   lyrics+glow  lyrics+glow   lyrics only          |
|  [ preview ]  [ preview ]  [ preview ]           |
|   ...                                            |
|--------------------------------------------------|
|  Hover a pack to preview it live. Click to apply.|
+--------------------------------------------------+
```

### 6.4 GNOME top bar

```
Activities        [ ♪ Current lyric line here ]       clock    status icons
```

Clicking the line opens a small menu: now playing, glow on or off, pack switch, open app. The line is optional and can be turned off.

## 7. Style Pack anatomy

A pack is data and CSS. It may set:

| Group | What a pack controls |
|---|---|
| Lyrics | Font, sizes, weights, alignment, line spacing, blur, word-fill style, background treatment |
| Colour | Palette mapping rules, saturation and lightness bounds, fixed colours if desired |
| Glow | Edges used, thickness, core and halo ratios, audio mapping, idle behaviour |
| Motion | Overrides to the motion tokens within safe limits |
| Spotify theme (optional) | Name of a Spicetify theme and colour scheme to apply |
| Metadata | Name, author, version, licence, preview images |

Packs **cannot** run scripts and cannot exceed global safety caps (maximum glow brightness, minimum text contrast, flash rate).

## 8. States and microcopy

| Situation | What the user sees | Tone |
|---|---|---|
| No player running | Idle screen with a play hint | Friendly |
| Player found, no lyrics | Art and *No synced lyrics found* with *Try another source* and *Adjust timing* | Calm, helpful |
| Lyrics are line-level only | *Line sync* badge | Neutral |
| Network offline | Cached lyrics still work; a small offline note | Neutral |
| Glow unavailable on this desktop | Plain-language reason and the fallback | Honest |
| Extension crashed or disabled for safety | Notice with a re-enable button | Clear |

Writing rules: short sentences, no blame, no jargon on the main layer, one action per message.

## 9. Accessibility

- **Reduce motion:** follows the system setting; removes blur transitions, parallax and pulsing.
- **Contrast:** enforced by the palette rules in 3.1.
- **Keyboard:** every control reachable and visibly focused; documented shortcuts.
- **Screen readers:** settings and the compatibility screen expose labels and roles; the lyrics window offers a *Read current line* option rather than announcing every line.
- **Text size:** respects system text scaling; lyric size also has its own slider.
- **Colour independence:** statuses use icons and words, not colour alone.

## 10. Desktop integration

- Follow the system light or dark preference and, where available, the accent colour (*verify*: availability through the desktop settings portal).
- Use standard window controls and respect tiling and snapping.
- The GNOME extension's preferences use GNOME's own preference widgets.
- Notifications only for important events (extension crash, update needed); never per song.

## 11. Website design

**Structure of the landing page**

1. Hero: a short looping demo of lyrics plus glow on a real GNOME desktop.
2. Three feature blocks: Lyrics, Ambient glow, Style Packs.
3. **Compatibility table** that states plainly which features work on which desktops.
4. Privacy block: no microphone, no accounts, nothing leaves your machine except lyric lookups.
5. Install: copy-paste commands for each package format.
6. Pack gallery preview and a link to the contribution guide.
7. FAQ: Wayland, Spotify Snap versus deb, why a GNOME extension, how to uninstall.

**Tone:** confident, plain, a little warm; no overclaiming. Product screenshots use real captures only.

## 12. Design deliverables and process

1. Palette and typography tokens as a single shared file used by the app, the extension and the site.
2. High-fidelity mockups of the four wireframed screens.
3. A clickable prototype of the Pack switcher.
4. A glow motion study (short screen recordings) tested at real brightness in a dark room and in daylight.
5. Usability tests with five users, including at least two who have never used Linux customisation tools.

## 13. Design QA checklist

- Contrast passes on twenty varied album covers, including near-greyscale and very bright art.
- Text never overlaps the album art in a way that hurts legibility.
- Glow does not hide window edges, panel buttons or scroll bars, and never blocks clicks.
- Reduce-motion verified on every surface.
- Light and dark mode both reviewed.
- All states in section 8 have designed screens.

## 14. Verification notes

Nothing in this document comes from usability research; it is a design proposal informed by what Verci, Lumn and Spicetify offer. The accessibility thresholds are quoted from general knowledge and should be checked against the official WCAG text before they become requirements. Every number is a tuning starting point.
