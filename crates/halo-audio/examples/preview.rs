//! Analyse generated mono 48 kHz PCM on stdin for the offline preview.
use halo_audio::{Meter, Rhythm, HOP, N};
use std::io::{self, Read};
fn main() {
    let mut input = io::stdin().lock();
    let mut meter = Meter::default();
    let mut rhythm = Rhythm::default();
    let mut buf = [0; N * 2];
    loop {
        buf.copy_within(2 * HOP.., 0);
        if input.read_exact(&mut buf[2 * HOP..]).is_err() {
            break;
        }
        let (bands, level) = meter.process(&buf);
        let (hit, pulse, bpm) = rhythm.update(&bands);
        println!("[{bands:?},{level},{hit},{pulse},{bpm}]");
    }
}
