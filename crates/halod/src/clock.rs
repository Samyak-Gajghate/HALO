//! Predicted playback position with drift correction (Technical §4.3).
//! All monotonic timestamps are caller-supplied milliseconds; no wall clock.
use halo_proto::ClockAnchor;

pub fn monotonic_ms() -> u64 {
    let now = rustix::time::clock_gettime(rustix::time::ClockId::Monotonic);
    now.tv_sec as u64 * 1000 + now.tv_nsec as u64 / 1_000_000
}

/// Repeated zero readings while playing are ambiguous. Trust an explicit
/// Seeked even for these players, and recover on the next positive reading.
#[derive(Default)]
pub struct PositionHealth {
    zero_since: Option<u64>,
    stuck: bool,
}
impl PositionHealth {
    pub fn stuck(&self) -> bool {
        self.stuck
    }
    pub fn observe(&mut self, now: u64, playing: bool, position: Option<f64>) -> bool {
        if position.is_some_and(|p| p > 0.0) {
            *self = Self::default();
        } else if playing && position == Some(0.0) {
            let start = *self.zero_since.get_or_insert(now);
            self.stuck |= now.saturating_sub(start) >= 750;
        } else {
            self.zero_since = None;
        }
        self.stuck
    }
}

pub const POLL_INTERVAL_MS: u64 = 2_000;
pub const IGNORE_ERROR_BELOW_MS: f64 = 80.0;
pub const SLEW_ERROR_BELOW_MS: f64 = 250.0;
pub const SLEW_DIVISOR: f64 = 4.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Correction {
    Skipped,
    Ignored,
    Slewed,
    Jumped,
}

#[derive(Debug, Clone)]
pub struct PlaybackClock {
    anchor_pos_ms: f64,
    anchor_mono_ms: u64,
    rate: f64,
    playing: bool,
    position_always_zero: bool,
    lyrics_offset_ms: i32,
}

impl PlaybackClock {
    pub fn new(mono_ms: u64) -> Self {
        Self {
            anchor_pos_ms: 0.0,
            anchor_mono_ms: mono_ms,
            rate: 1.0,
            playing: false,
            position_always_zero: false,
            lyrics_offset_ms: 0,
        }
    }
    pub fn set_position_always_zero(&mut self, value: bool) {
        self.position_always_zero = value;
    }
    pub fn set_lyrics_offset_ms(&mut self, value: i32) {
        self.lyrics_offset_ms = value;
    }
    pub fn predicted_ms(&self, mono_ms: u64) -> f64 {
        if self.playing {
            self.anchor_pos_ms + mono_ms.saturating_sub(self.anchor_mono_ms) as f64 * self.rate
        } else {
            self.anchor_pos_ms
        }
    }
    fn reanchor(&mut self, position_ms: f64, mono_ms: u64) {
        self.anchor_pos_ms = position_ms.max(0.0);
        self.anchor_mono_ms = mono_ms;
    }
    pub fn track_changed(&mut self, mono_ms: u64, reported_ms: Option<f64>) {
        let sane = if self.position_always_zero {
            None
        } else {
            reported_ms.filter(|p| p.is_finite() && *p >= 0.0)
        };
        self.reanchor(sane.unwrap_or(0.0), mono_ms);
    }
    pub fn play_state_changed(&mut self, mono_ms: u64, playing: bool, reported_ms: Option<f64>) {
        let predicted = self.predicted_ms(mono_ms);
        let sane = if self.position_always_zero {
            None
        } else {
            reported_ms.filter(|p| p.is_finite() && *p >= 0.0)
        };
        self.reanchor(sane.unwrap_or(predicted), mono_ms);
        self.playing = playing;
    }
    pub fn rate_changed(&mut self, mono_ms: u64, rate: f64) {
        let predicted = self.predicted_ms(mono_ms);
        self.reanchor(predicted, mono_ms);
        if rate.is_finite() && rate >= 0.0 {
            self.rate = rate;
        }
    }
    pub fn seeked(&mut self, mono_ms: u64, position_ms: f64) {
        if position_ms.is_finite() && position_ms >= 0.0 {
            self.reanchor(position_ms, mono_ms);
        }
    }
    pub fn poll(&mut self, mono_ms: u64, reported_ms: Option<f64>) -> Correction {
        if !self.playing || self.position_always_zero {
            return Correction::Skipped;
        }
        let Some(reported) = reported_ms.filter(|p| p.is_finite() && *p >= 0.0) else {
            return Correction::Skipped;
        };
        let predicted = self.predicted_ms(mono_ms);
        let error = reported - predicted;
        if error.abs() < IGNORE_ERROR_BELOW_MS {
            Correction::Ignored
        } else if error.abs() < SLEW_ERROR_BELOW_MS {
            self.reanchor(predicted + error / SLEW_DIVISOR, mono_ms);
            Correction::Slewed
        } else {
            self.reanchor(reported, mono_ms);
            Correction::Jumped
        }
    }
    pub fn published_anchor(&self) -> ClockAnchor {
        // Linux CLOCK_MONOTONIC is shared with the GTK presenter.
        ClockAnchor {
            position_s: (self.anchor_pos_ms + f64::from(self.lyrics_offset_ms)) / 1_000.0,
            mono_us: i64::try_from(self.anchor_mono_ms.saturating_mul(1_000)).unwrap_or(i64::MAX),
            rate: self.rate,
            playing: self.playing,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn playing() -> PlaybackClock {
        let mut c = PlaybackClock::new(0);
        c.play_state_changed(0, true, Some(0.0));
        c
    }
    #[test]
    fn position_health_is_track_local() {
        let mut h = PositionHealth::default();
        assert!(!h.observe(0, true, Some(0.0)));
        assert!(!h.observe(400, false, Some(0.0)));
        assert!(!h.observe(900, true, Some(0.0)));
        assert!(h.observe(1700, true, Some(0.0)));
        assert!(h.observe(1900, false, Some(0.0)));
        assert!(!h.observe(2000, true, Some(1050.0)));
    }
    #[test]
    fn play_advances() {
        let c = playing();
        assert_eq!(c.predicted_ms(1_500), 1_500.0);
    }
    #[test]
    fn pause_freezes() {
        let mut c = playing();
        c.play_state_changed(1_000, false, None);
        assert_eq!(c.predicted_ms(6_000), 1_000.0);
    }
    #[test]
    fn seek_is_authoritative() {
        let mut c = playing();
        c.seeked(500, 8_000.0);
        assert_eq!(c.predicted_ms(800), 8_300.0);
    }
    #[test]
    fn always_zero_ignores_poll_and_pauses_from_prediction() {
        let mut c = playing();
        c.set_position_always_zero(true);
        assert_eq!(c.poll(2_000, Some(0.0)), Correction::Skipped);
        c.play_state_changed(2_000, false, Some(0.0));
        assert_eq!(c.predicted_ms(9_000), 2_000.0);
    }
    #[test]
    fn small_drift_ignored() {
        let mut c = playing();
        assert_eq!(c.poll(2_000, Some(2_060.0)), Correction::Ignored);
        assert_eq!(c.predicted_ms(2_000), 2_000.0);
    }
    #[test]
    fn moderate_drift_slews_quarter_error() {
        let mut c = playing();
        assert_eq!(c.poll(2_000, Some(2_200.0)), Correction::Slewed);
        assert_eq!(c.predicted_ms(2_000), 2_050.0);
    }
    #[test]
    fn large_drift_jumps() {
        let mut c = playing();
        assert_eq!(c.poll(2_000, Some(2_300.0)), Correction::Jumped);
        assert_eq!(c.predicted_ms(2_000), 2_300.0);
    }
    #[test]
    fn offsets_are_on_published_anchor() {
        let mut c = playing();
        c.set_lyrics_offset_ms(150);
        assert_eq!(c.published_anchor().position_s, 0.15);
    }
    #[test]
    fn late_seeked_correction() {
        let mut c = playing();
        c.seeked(5_000, 2_000.0);
        assert_eq!(c.predicted_ms(5_400), 2_400.0);
    }
}
