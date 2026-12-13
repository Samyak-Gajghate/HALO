import type {ClockAnchor, NowPlaying} from './types';
import type {HaloBridge} from './bridge';

// Line-only renderer. No AMLL source code or third-party lyric renderer.
// VERIFY: monotonic epoch isn't shared with a browser; use event arrival time.
const title = document.querySelector<HTMLElement>('#title')!;
const artist = document.querySelector<HTMLElement>('#artist')!;
const lines = document.querySelector<HTMLElement>('#lyrics')!;
const progress = document.querySelector<HTMLElement>('#progress')!;
const status = document.querySelector<HTMLElement>('#status')!;
const bridge: HaloBridge | undefined = window.haloBridge;

type Line = {start_ms: number; end_ms: number; text: string};
type Doc = {lines: Line[]; granularity: string};
let doc: Doc | undefined;
let anchor: ClockAnchor | undefined;
let receivedAt = performance.now();

function currentMs(): number {
  if (!anchor) return 0;
  const elapsed = anchor.playing ? (performance.now() - receivedAt) * anchor.rate : 0;
  return Math.max(0, anchor.position_s * 1000 + elapsed);
}
function render(): void {
  const time = currentMs();
  progress.textContent = `${Math.round(time / 1000)} s`;
  const elements = lines.querySelectorAll<HTMLElement>('[data-start]');
  let active = -1;
  doc?.lines.forEach((line, i) => { if (line.start_ms <= time) active = i; });
  elements.forEach((element, i) => element.classList.toggle('active', i === active));
  requestAnimationFrame(render);
}
function show(now: NowPlaying): void {
  title.textContent = now.title || 'Nothing playing';
  artist.textContent = now.artists.join(', ');
  doc = undefined;
  lines.replaceChildren();
}
async function loadLyrics(key: string): Promise<void> {
  if (!bridge) return;
  const json = await bridge.getLyrics(key);
  if (!json) { status.textContent = 'No synced lyrics found'; return; }
  const parsed: Doc = JSON.parse(json) as Doc;
  if (!Array.isArray(parsed.lines)) return;
  doc = parsed;
  lines.replaceChildren(...parsed.lines.map(line => {
    const node = document.createElement('p');
    node.dataset.start = String(line.start_ms);
    node.textContent = line.text;
    return node;
  }));
  status.textContent = 'Line sync';
}
if (bridge) {
  void bridge.getNowPlaying().then(now => { if (now) show(now); });
  bridge.onNowPlaying(show);
  bridge.onClock(value => { anchor = value; receivedAt = performance.now(); });
  bridge.onLyricsReady(key => { void loadLyrics(key); });
} else { status.textContent = 'Daemon bridge unavailable (Tauri integration pending)'; }
requestAnimationFrame(render);
