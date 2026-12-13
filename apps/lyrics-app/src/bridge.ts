import type {ClockAnchor, NowPlaying} from './types';

// The Tauri backend alone may access the D-Bus session bus.
// VERIFY(S1): Tauri's JS bridge API and event delivery after installing the selected shell.
// No browser WebSocket, HTTP endpoint or polling listener is permitted.
export interface HaloBridge {
  getNowPlaying(): Promise<NowPlaying | null>;
  getLyrics(trackKey: string): Promise<string>;
  onNowPlaying(callback: (now: NowPlaying) => void): () => void;
  onClock(callback: (anchor: ClockAnchor) => void): () => void;
  onLyricsReady(callback: (key: string) => void): () => void;
}

declare global {
  interface Window { haloBridge?: HaloBridge }
}
