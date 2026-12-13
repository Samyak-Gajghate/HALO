// TODO(Phase 1): Mirror halo-proto only after wire mapping is verified.
export interface ClockAnchor {
  position_s: number;
  mono_us: number;
  rate: number;
  playing: boolean;
}
export interface NowPlaying {
  player: string;
  title: string;
  artists: string[];
  album: string;
  art_url: string | null;
  track_id: string | null;
  duration_ms: number | null;
  playing: boolean;
}
