use super::*;
use halo_audio::{Meter, Rhythm, HOP, N};
use tokio::{
    io::AsyncReadExt,
    process::Command,
    time::{sleep, timeout},
};
pub async fn run(conn: zbus::Connection, state: Arc<Mutex<Snapshot>>) {
    let Ok(bus) = SignalEmitter::new(&conn, "/org/example/Halo1/Core") else {
        return;
    };
    let enabled = || {
        let s = state.lock().unwrap();
        s.glow_enabled && s.now.as_ref().is_some_and(|n| n.playing)
    };
    loop {
        while !enabled() {
            sleep(Duration::from_millis(200)).await;
        }
        // Explicit output monitor only. Never fall back to the default input.
        let Ok(mut child) = Command::new("parec")
            .args([
                "--device=@DEFAULT_MONITOR@",
                "--format=s16le",
                "--channels=1",
                "--rate=48000",
                "--latency-msec=24",
                "--raw",
            ])
            .stdout(std::process::Stdio::piped())
            .kill_on_drop(true)
            .spawn()
        else {
            sleep(Duration::from_secs(3)).await;
            continue;
        };
        let mut stream = child.stdout.take().unwrap();
        let mut meter = Meter::default();
        let mut rhythm = Rhythm::default();
        let mut buf = [0; N * 2];
        while enabled() {
            buf.copy_within(2 * HOP.., 0);
            if !matches!(
                timeout(
                    Duration::from_millis(500),
                    stream.read_exact(&mut buf[2 * HOP..])
                )
                .await,
                Ok(Ok(_))
            ) {
                break;
            }
            let (bands, level) = meter.process(&buf);
            let (attack, pulse, bpm) = rhythm.update(&bands);
            if HaloService::rhythm(&bus, attack, pulse, bpm).await.is_err() {
                return;
            }
            if HaloService::spectrum(&bus, bands, level).await.is_err() {
                return;
            }
        }
        let _ = child.kill().await;
        let _ = HaloService::rhythm(&bus, false, 0., 0.).await;
        let _ = HaloService::spectrum(&bus, vec![0.; 10], 0.).await;
        sleep(Duration::from_millis(if enabled() { 2000 } else { 100 })).await;
    }
}
