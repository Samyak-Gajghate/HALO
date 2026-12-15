//! In-memory radix-2 FFT for mono 48 kHz signed PCM.
use std::f64::consts::TAU;
pub const N: usize = 2048;
#[derive(Default)]
pub struct Meter {
    peak: f64,
    level: f64,
}
impl Meter {
    pub fn process(&mut self, bytes: &[u8; N * 2]) -> (Vec<f64>, f64) {
        let mut re = [0.; N];
        let mut im = [0.; N];
        let mut sum = 0.;
        for (i, b) in bytes.as_chunks::<2>().0.iter().enumerate() {
            let x = f64::from(i16::from_le_bytes(*b)) / 32768.;
            sum += x * x;
            re[i.reverse_bits() >> (usize::BITS - N.ilog2())] =
                x * (1. - (TAU * i as f64 / N as f64).cos()) * 0.5;
        }
        let mut n = 2;
        while n <= N {
            for k in 0..n / 2 {
                let (s, c) = (-TAU * k as f64 / n as f64).sin_cos();
                for i in (k..N).step_by(n) {
                    let j = i + n / 2;
                    let a = c * re[j] - s * im[j];
                    let b = c * im[j] + s * re[j];
                    re[j] = re[i] - a;
                    im[j] = im[i] - b;
                    re[i] += a;
                    im[i] += b;
                }
            }
            n *= 2;
        }
        let bands = (0..10)
            .map(|i| {
                ((1 << i)..(2 << i))
                    .map(|j| re[j].hypot(im[j]) * 4. / N as f64)
                    .fold(0., f64::max)
                    .min(1.)
            })
            .collect();
        let rms = (sum / N as f64).sqrt();
        self.peak = (self.peak * 0.985).max(rms).max(0.025);
        let target = if rms < 0.001 { 0. } else { rms / self.peak };
        self.level += (target - self.level) * if target > self.level { 0.28 } else { 0.11 };
        (bands, self.level)
    }
}
#[test]
fn tone_and_silence() {
    let mut meter = Meter::default();
    let mut buf = [0; N * 2];
    for (i, b) in buf.as_chunks_mut::<2>().0.iter_mut().enumerate() {
        b.copy_from_slice(
            &((16000. * (TAU * 20. * i as f64 / N as f64).sin()) as i16).to_le_bytes(),
        );
    }
    let (bands, e) = meter.process(&buf);
    assert!(bands[4] > 0.45 && e > 0.);
    for _ in 0..45 {
        meter.process(&[0; N * 2]);
    }
    assert!(meter.level < 0.01);
}

// Work in sample time, independent of scheduler jitter and display frame rate.
pub const HOP: usize = N / 2;
const STEP: f64 = HOP as f64 / 48000.0;

#[derive(Default)]
pub struct Rhythm {
    previous: [f64; 10],
    noise: f64,
    deviation: f64,
    frame: u64,
    last: Option<u64>,
    intervals: std::collections::VecDeque<f64>,
    bpm: f64,
    pulse: f64,
}

impl Rhythm {
    /// Positive spectral flux emphasises fresh bass attacks over sustained loudness.
    /// Returns (new attack, decaying pulse, estimated BPM or zero if unstable).
    pub fn update(&mut self, bands: &[f64]) -> (bool, f64, f64) {
        self.frame += 1;
        let mut flux = 0.0;
        for (i, (previous, bin)) in self.previous.iter_mut().zip(bands).enumerate() {
            let current = (1.0 + 80.0 * bin.clamp(0.0, 1.0)).ln();
            let weight = match i {
                0..=3 => 1.,
                4..=5 => 0.53,
                _ => 0.18,
            };
            flux += (current - *previous).max(0.) * weight;
            *previous = current;
        }
        let elapsed = self.last.map(|n| (self.frame - n) as f64 * STEP);
        if elapsed.is_some_and(|s| s > 1.5) {
            self.intervals.clear();
            self.bpm = 0.;
        }
        let threshold = (self.noise + 2.4 * self.deviation).max(0.48);
        let hit = flux > threshold && elapsed.is_none_or(|s| s >= 0.265);
        self.deviation += 0.045 * ((flux - self.noise).abs() - self.deviation);
        self.noise += 0.045 * (flux - self.noise);
        self.pulse *= (-STEP / 0.155).exp();
        if hit {
            self.pulse = 1.;
            if let Some(interval) = elapsed.filter(|s| *s <= 1.) {
                if self.intervals.len() == 8 {
                    self.intervals.pop_front();
                }
                self.intervals.push_back(interval);
                let mut samples = Vec::from(self.intervals.clone());
                samples.sort_by(f64::total_cmp);
                let middle = samples[samples.len() / 2];
                samples.retain(|s| (s - middle).abs() <= middle * 0.12);
                self.bpm = if samples.len() >= 3 && samples.len() * 3 >= self.intervals.len() * 2 {
                    (60. * samples.len() as f64 / samples.iter().sum::<f64>()).round()
                } else {
                    0.
                };
            }
            self.last = Some(self.frame);
        }
        (hit, self.pulse, self.bpm)
    }
}

#[test]
fn kick_tracks_sample_clock_and_expires() {
    for tempo in [80., 100., 120., 150.] {
        let mut rhythm = Rhythm::default();
        let mut bpm = 0.;
        let mut hits = 0;
        let mut previous = -1.;
        for i in 0..460 {
            let beat = (f64::from(i) * STEP * tempo / 60.).floor();
            let mut bands = [0.; 10];
            if beat != previous {
                bands[1] = 0.4;
                hits += 1;
            }
            let (hit, _, estimate) = rhythm.update(&bands);
            assert_eq!(hit, beat != previous);
            previous = beat;
            bpm = estimate;
        }
        assert!(hits > 10 && (tempo - bpm).abs() <= 2., "{tempo}: {bpm}");
        for _ in 0..100 {
            rhythm.update(&[0.; 10]);
        }
        let (hit, pulse, bpm) = rhythm.update(&[0.; 10]);
        assert!(!hit && pulse < 0.001 && bpm == 0.);
    }
}
#[test]
fn sustained_tone_does_not_pump() {
    let mut r = Rhythm::default();
    assert!(r.update(&[0.15; 10]).0);
    for _ in 0..256 {
        assert!(!r.update(&[0.15; 10]).0);
    }
}
