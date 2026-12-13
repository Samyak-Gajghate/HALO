//! Session daemon with opt-in output monitor capture.
mod archive;
mod audio;
mod clock;
mod mpris;
pub mod packs;
mod palette;
mod service;

use clock::{monotonic_ms, PlaybackClock, PositionHealth, POLL_INTERVAL_MS};
use futures_util::StreamExt;
use std::{
    sync::{Arc, Mutex},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
const PLAYER_SCAN_MS: u64 = 250; // VERIFY(S2): CPU/latency on actual players.
use halo_lyrics::{
    cache::LyricsCache,
    providers::{AmllProvider, LrclibProvider, Provider},
    resolver::{resolve, ResolveOutcome, TrackKey},
};
use service::{HaloService, Snapshot};
use zbus::object_server::SignalEmitter;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    tokio::task::LocalSet::new().run_until(run()).await
}
async fn run() -> Result<(), Box<dyn std::error::Error>> {
    const BUS: &str = "org.example.Halo1.Core"; // VERIFY: placeholder name from Technical §4.7.
    const PATH: &str = "/org/example/Halo1/Core"; // VERIFY: object path absent from source docs.
    let cache_path = std::env::var_os("XDG_CACHE_HOME")
        .map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| std::path::PathBuf::from(h).join(".cache")))
        .ok_or("HOME or XDG_CACHE_HOME required")?
        .join("halo/lyrics.sqlite");
    if let Some(parent) = cache_path.parent() {
        std::fs::create_dir_all(parent)?;
    }
    LyricsCache::open(&cache_path)?;
    if std::env::args().nth(1).as_deref() == Some("unpack") {
        let args: Vec<_> = std::env::args_os().collect();
        if args.len() != 4 {
            return Err("usage: halod unpack ARCHIVE DEST".into());
        }
        archive::unpack_halopack(
            std::fs::File::open(&args[2])?,
            std::path::Path::new(&args[3]),
        )?;
        return Ok(());
    }
    // Apply the saved player filter before the first MPRIS metadata request.
    let excluded = std::env::var_os("XDG_CONFIG_HOME")
        .filter(|path| !path.is_empty())
        .map(std::path::PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| std::path::PathBuf::from(h).join(".config")))
        .and_then(|root| std::fs::read(root.join("halo/preferences.json")).ok())
        .and_then(|bytes| serde_json::from_slice::<serde_json::Value>(&bytes).ok())
        .and_then(|mut prefs| serde_json::from_value(prefs.get_mut("excluded")?.take()).ok())
        .unwrap_or_default();
    let state = Arc::new(Mutex::new(Snapshot {
        excluded,
        active_pack: "aurora".into(),
        ..Default::default()
    }));
    let conn = zbus::connection::Builder::session()
        .name(BUS)
        .serve_at(
            PATH,
            HaloService {
                state: state.clone(),
                cache_path: cache_path.clone(),
            },
        )
        .build()
        .await?;
    let emitter = SignalEmitter::new(&conn, PATH)?;
    tokio::spawn(audio::run(conn.clone(), state.clone()));
    let mut health = PositionHealth::default();
    let mut manual = false;
    let mut seeks = None;
    let mut clock = PlaybackClock::new(0);
    let mut current: Option<halo_proto::NowPlaying> = None;
    let mut last_poll_ms = 0u64;
    let mut last_active: Option<String> = None;
    let mut lookup = None::<tokio::task::JoinHandle<()>>;
    let mut previous_online = (false, false);
    loop {
        let excluded = state.lock().expect("state").excluded.clone();
        match mpris::scan(&conn, &excluded).await {
            Ok(observations) => {
                let now_ms = monotonic_ms();
                let chosen = mpris::choose_active(&observations, last_active.as_deref());
                let next = chosen.map(|o| o.track.clone());
                if let Some(o) = chosen {
                    last_active = Some(o.track.player.clone());
                }
                let (online, amll) = {
                    let s = state.lock().unwrap();
                    (s.online, s.amll)
                };
                let track_changed = current.as_ref().map(|t| {
                    (
                        &t.player,
                        &t.title,
                        &t.artists,
                        &t.album,
                        &t.duration_ms,
                        &t.track_id,
                    )
                }) != next.as_ref().map(|t| {
                    (
                        &t.player,
                        &t.title,
                        &t.artists,
                        &t.album,
                        &t.duration_ms,
                        &t.track_id,
                    )
                });
                let refresh = track_changed
                    || (online, amll) != previous_online
                    || current.as_ref().map(|t| &t.art_url) != next.as_ref().map(|t| &t.art_url);
                previous_online = (online, amll);
                if track_changed {
                    manual = false;
                    health = PositionHealth::default();
                    seeks = None;
                    last_poll_ms = now_ms;
                    state.lock().unwrap().alignment = None;
                }
                let was_stuck = health.stuck();
                let stuck =
                    chosen.is_some_and(|o| health.observe(now_ms, o.track.playing, o.position_ms));
                clock.set_position_always_zero(stuck || manual);
                if let Some(o) = chosen {
                    if seeks.is_none() {
                        seeks = mpris::seeks(&conn, &o.track.player).await.ok();
                    }
                    if track_changed {
                        clock.track_changed(now_ms, o.position_ms);
                    }
                    if track_changed
                        || current
                            .as_ref()
                            .is_some_and(|c| c.playing != o.track.playing)
                    {
                        clock.play_state_changed(now_ms, o.track.playing, o.position_ms);
                    }
                    clock.rate_changed(now_ms, o.rate);
                    if !o.track.playing && !stuck && !manual {
                        if let Some(pos) = o.position_ms {
                            clock.seeked(now_ms, pos);
                        }
                    }
                    if was_stuck && !stuck {
                        manual = false;
                        clock.set_position_always_zero(false);
                        if let Some(pos) = o.position_ms {
                            clock.seeked(now_ms, pos);
                        }
                        last_poll_ms = now_ms;
                    } else if now_ms.saturating_sub(last_poll_ms) >= POLL_INTERVAL_MS {
                        clock.poll(now_ms, o.position_ms);
                        last_poll_ms = now_ms;
                    }
                    let mut snapshot = state.lock().unwrap();
                    let alignment = snapshot.alignment.take();
                    if let Some((stamp, Some(at))) = alignment {
                        manual = true;
                        let a = clock.published_anchor();
                        let elapsed = if a.playing {
                            now_ms.saturating_sub(stamp) as f64 * a.rate
                        } else {
                            0.0
                        };
                        clock.seeked(now_ms, at as f64 + elapsed);
                    } else if alignment.is_some() {
                        manual = false;
                        if !stuck {
                            if let Some(pos) = o.position_ms {
                                clock.seeked(now_ms, pos);
                            }
                        }
                    }
                    snapshot.estimated = stuck || manual || o.position_ms.is_none();
                } else {
                    clock.play_state_changed(now_ms, false, None);
                }
                if refresh {
                    if let Some(task) = lookup.take() {
                        task.abort();
                    }
                    current = next.clone();
                    {
                        let mut snapshot = state.lock().expect("state");
                        snapshot.now = next.clone();
                        snapshot.lyrics.clear();
                    }
                    if next.is_none() {
                        HaloService::now_playing_changed(&emitter, Default::default()).await?;
                    }
                    if let Some(track) = &next {
                        HaloService::now_playing_changed(
                            &emitter,
                            service::now_changed_dict(track),
                        )
                        .await?;
                        let key = TrackKey {
                            artist: track.artists.first().cloned().unwrap_or_default(),
                            title: track.title.clone(),
                            album: track.album.clone(),
                            duration_ms: track.duration_ms.unwrap_or(0),
                        };
                        let cache_key = key.normalized();
                        let unix_s = SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() as i64;
                        let shared = state.clone();
                        let path = cache_path.clone();
                        let connection = conn.clone();
                        let words = track
                            .track_id
                            .as_deref()
                            .filter(|_| amll)
                            .and_then(AmllProvider::from_track);
                        lookup = Some(tokio::task::spawn_local(async move {
                            let mut providers: Vec<Arc<dyn Provider>> =
                                if online && !key.title.is_empty() && !key.artist.is_empty() {
                                    vec![Arc::new(LrclibProvider)]
                                } else {
                                    vec![]
                                };
                            if let Some(provider) = words {
                                providers.push(Arc::new(provider));
                            }
                            let Ok(cache) = LyricsCache::open(&path) else {
                                return;
                            };
                            let result = resolve(&cache, &key, &providers, unix_s).await;
                            if let Ok(ResolveOutcome::Found(doc)) = result {
                                shared
                                    .lock()
                                    .unwrap()
                                    .lyrics
                                    .entry(cache_key.clone())
                                    .or_insert(doc);
                                if let Ok(bus) = SignalEmitter::new(&connection, PATH) {
                                    let _ = HaloService::lyrics_ready(&bus, &cache_key).await;
                                }
                            }
                        }));
                    }
                } else {
                    current = next;
                    state.lock().expect("state").now = current.clone();
                }
                clock.set_lyrics_offset_ms(state.lock().expect("state").offset_ms);
                clock.rate_changed(monotonic_ms(), clock.published_anchor().rate);
                let anchor = clock.published_anchor();
                HaloService::clock_anchor(
                    &emitter,
                    anchor.position_s,
                    anchor.mono_us,
                    anchor.rate,
                    anchor.playing,
                )
                .await?;
            }
            Err(error) => eprintln!("MPRIS scan failed: {error}"),
        }
        let delay = tokio::time::sleep(Duration::from_millis(PLAYER_SCAN_MS));
        tokio::pin!(delay);
        if let Some(stream) = &mut seeks {
            loop {
                tokio::select! {
                    _ = &mut delay => break,
                    message = stream.next() => {
                        let Some(msg) = message else { seeks = None; break; };
                        if let Ok(pos) = msg.body().deserialize::<i64>() {
                            if pos >= 0 {
                                manual = false;
                                last_poll_ms = monotonic_ms();
                                state.lock().unwrap().alignment = None;
                                clock.seeked(last_poll_ms, pos as f64 / 1000.0);
                                let a = clock.published_anchor();
                                HaloService::clock_anchor(&emitter, a.position_s, a.mono_us, a.rate, a.playing).await?;
                            }
                        }
                    }
                }
            }
        } else {
            delay.await;
        }
    }
}
