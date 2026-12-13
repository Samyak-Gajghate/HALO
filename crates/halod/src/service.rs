//! D-Bus implementation. XML in halo-proto is authoritative.
//! VERIFY: macro-generated wire method/property casing and a{sv} marshalling against installed zbus version.
use halo_proto::{LyricsDoc, NowPlaying};
use std::{
    collections::HashMap,
    sync::{Arc, Mutex},
};
use zbus::{interface, object_server::SignalEmitter, OwnedVariant, Variant};

#[derive(Default)]
pub struct Snapshot {
    pub now: Option<NowPlaying>,
    pub lyrics: HashMap<String, LyricsDoc>,
    pub online: bool,
    pub amll: bool,
    pub glow_enabled: bool,
    pub excluded: Vec<String>,
    pub active_pack: String,
    pub offset_ms: i32,
    pub alignment: Option<(u64, Option<u64>)>,
    pub estimated: bool,
}

pub struct HaloService {
    pub cache_path: std::path::PathBuf,
    pub state: Arc<Mutex<Snapshot>>,
}

fn variant(s: &str) -> OwnedVariant {
    // VERIFY: the Value -> OwnedVariant conversion must be checked with a pinned zvariant.
    OwnedVariant::try_from(Variant::from(s)).expect("string variant")
}

pub fn track_key(now: &NowPlaying) -> String {
    halo_lyrics::resolver::TrackKey {
        artist: now.artists.first().cloned().unwrap_or_default(),
        title: now.title.clone(),
        album: now.album.clone(),
        duration_ms: now.duration_ms.unwrap_or_default(),
    }
    .normalized()
}

#[interface(name = "org.example.Halo1.Core")]
impl HaloService {
    #[zbus(property)]
    fn version(&self) -> &str {
        "0.0.0"
    }
    #[zbus(property)]
    fn glow_enabled(&self) -> bool {
        self.state.lock().expect("state").glow_enabled
    }
    #[zbus(property)]
    fn set_glow_enabled(&self, value: bool) {
        self.state.lock().expect("state").glow_enabled = value;
    }
    #[zbus(property)]
    fn excluded_players(&self) -> Vec<String> {
        self.state.lock().expect("state").excluded.clone()
    }
    #[zbus(property)]
    fn set_excluded_players(&self, value: Vec<String>) {
        self.state.lock().expect("state").excluded = value;
    }
    #[zbus(property)]
    fn active_pack(&self) -> String {
        self.state.lock().expect("state").active_pack.clone()
    }
    #[zbus(property)]
    fn set_active_pack(&self, value: String) {
        self.state.lock().expect("state").active_pack = value;
    }
    #[zbus(property)]
    fn lyrics_offset_ms(&self) -> i32 {
        self.state.lock().expect("state").offset_ms
    }
    #[zbus(property)]
    fn set_lyrics_offset_ms(&self, value: i32) {
        self.state.lock().expect("state").offset_ms = value;
    }
    #[zbus(property)]
    fn amll(&self) -> bool {
        self.state.lock().unwrap().amll
    }
    #[zbus(property)]
    fn set_amll(&self, value: bool) {
        self.state.lock().unwrap().amll = value && std::env::var_os("HALO_OFFLINE").is_none();
    }
    #[zbus(property)]
    fn online(&self) -> bool {
        self.state.lock().unwrap().online
    }
    #[zbus(property)]
    fn set_online(&self, value: bool) {
        self.state.lock().unwrap().online = value && std::env::var_os("HALO_OFFLINE").is_none();
    }
    async fn style(
        &self,
        pixels: Vec<u8>,
        settings: &str,
        #[zbus(signal_emitter)] bus: SignalEmitter<'_>,
    ) -> zbus::fdo::Result<String> {
        if pixels.len() > 12288 || settings.len() > 1024 {
            return Err(zbus::fdo::Error::InvalidArgs("Oversized style".into()));
        }
        let rgb: Vec<_> = pixels.chunks_exact(3).map(|c| [c[0], c[1], c[2]]).collect();
        let palette = serde_json::to_string(&crate::palette::from_rgb(&rgb)).unwrap();
        Self::palette_changed(
            &bus,
            HashMap::from([
                ("json".into(), variant(&palette)),
                ("settings".into(), variant(settings)),
            ]),
        )
        .await?;
        Ok(palette)
    }
    async fn presenter_ready(
        &self,
        #[zbus(signal_emitter)] bus: SignalEmitter<'_>,
    ) -> zbus::fdo::Result<()> {
        Self::presenter_connected(&bus).await?;
        Ok(())
    }
    #[zbus(signal)]
    pub async fn presenter_connected(bus: &SignalEmitter<'_>) -> zbus::Result<()>;
    fn get_now_playing(&self) -> HashMap<String, OwnedVariant> {
        let s = self.state.lock().expect("state");
        let mut map = HashMap::new();
        if let Some(now) = &s.now {
            map.insert(
                "json".into(),
                variant(&serde_json::to_string(now).unwrap_or_default()),
            );
            map.insert("key".into(), variant(&track_key(now)));
            // VERIFY: a{sv} semantic field schema is not specified in Technical §4.7.
        }
        map
    }
    async fn import_lyrics(
        &self,
        key: &str,
        input: &str,
        #[zbus(signal_emitter)] emitter: SignalEmitter<'_>,
    ) -> zbus::fdo::Result<()> {
        use zbus::fdo::Error;
        if input.len() > 524288 {
            return Err(Error::InvalidArgs("File exceeds 512 KiB".into()));
        }
        let doc = halo_lyrics::parse_synced("local", input)
            .map_err(|reason| Error::InvalidArgs(reason.into()))?;
        {
            let mut state = self.state.lock().expect("state");
            if state.now.as_ref().map(track_key).as_deref() != Some(key) {
                return Err(Error::Failed("Track changed".into()));
            }
            let cache = halo_lyrics::cache::LyricsCache::open(&self.cache_path)
                .map_err(|e| Error::Failed(e.to_string()))?;
            cache
                .store_hit(key, &doc)
                .map_err(|e| Error::Failed(e.to_string()))?;
            state.lyrics.insert(key.into(), doc);
        }
        Self::lyrics_ready(&emitter, key).await?;
        Ok(())
    }
    async fn forget_lyrics(
        &self,
        key: &str,
        #[zbus(signal_emitter)] bus: SignalEmitter<'_>,
    ) -> zbus::fdo::Result<()> {
        use zbus::fdo::Error;
        {
            let mut s = self.state.lock().unwrap();
            if !s.lyrics.contains_key(key) {
                return Err(Error::Failed("No lyrics for this track".into()));
            }
            halo_lyrics::cache::LyricsCache::open(&self.cache_path)
                .and_then(|db| db.forget(key))
                .map_err(|e| Error::Failed(e.to_string()))?;
            s.lyrics.remove(key);
        }
        Self::lyrics_ready(&bus, key).await?;
        Ok(())
    }
    fn align_lyrics(&self, key: &str, at_ms: u64) -> zbus::fdo::Result<()> {
        let mut state = self.state.lock().expect("state");
        if state.now.as_ref().map(track_key).as_deref() != Some(key)
            || !state
                .lyrics
                .get(key)
                .is_some_and(|doc| doc.lines.iter().any(|l| l.start_ms == at_ms))
        {
            return Err(zbus::fdo::Error::Failed("Track or line changed".into()));
        }
        state.alignment = Some((crate::clock::monotonic_ms(), Some(at_ms)));
        Ok(())
    }
    fn follow_player(&self, key: &str) -> zbus::fdo::Result<()> {
        let mut state = self.state.lock().expect("state");
        if state.now.as_ref().map(track_key).as_deref() != Some(key) {
            return Err(zbus::fdo::Error::Failed("Track changed".into()));
        }
        state.alignment = Some((crate::clock::monotonic_ms(), None));
        Ok(())
    }
    fn get_lyrics(&self, track_key: &str) -> String {
        let s = self.state.lock().expect("state");
        s.lyrics
            .get(track_key)
            .and_then(|doc| serde_json::to_string(doc).ok())
            .unwrap_or_default()
    }
    fn list_packs(&self) -> Vec<String> {
        let mut packs = vec!["aurora".into()];
        let root = std::env::var_os("XDG_DATA_HOME")
            .map(std::path::PathBuf::from)
            .or_else(|| {
                std::env::var_os("HOME").map(|p| std::path::PathBuf::from(p).join(".local/share"))
            });
        if let Some(root) = root {
            for entry in std::fs::read_dir(root.join("halo/packs"))
                .into_iter()
                .flatten()
                .flatten()
            {
                if entry.file_type().is_ok_and(|t| t.is_dir()) {
                    if let Ok(pack) = crate::packs::validate_directory(&entry.path()) {
                        if entry.file_name() == pack.id.as_str() {
                            packs.push(pack.id);
                        }
                    }
                }
            }
        }
        packs.sort();
        packs.dedup();
        packs
    }
    fn doctor(&self) -> HashMap<String, OwnedVariant> {
        let s = self.state.lock().expect("state");
        let mut result = HashMap::new();
        result.insert(
            "timing".into(),
            variant(if s.estimated { "Estimated" } else { "Player" }),
        );
        result.insert(
            "player".into(),
            variant(if s.now.is_some() {
                "found"
            } else {
                "not found"
            }),
        );
        result.insert(
            "lyrics".into(),
            variant(if !s.online {
                "Local LRC and cache"
            } else {
                "LRCLIB and local LRC"
            }),
        );
        result.insert(
            "glow".into(),
            variant(if s.glow_enabled {
                "Output monitor requested"
            } else {
                "Off"
            }),
        );
        result.insert(
            "session".into(),
            variant(&std::env::var("XDG_SESSION_TYPE").unwrap_or_default()),
        );
        result
    }
    #[zbus(signal)]
    pub async fn now_playing_changed(
        emitter: &SignalEmitter<'_>,
        value: HashMap<String, OwnedVariant>,
    ) -> zbus::Result<()>;
    #[zbus(signal)]
    pub async fn clock_anchor(
        emitter: &SignalEmitter<'_>,
        position_s: f64,
        mono_us: i64,
        rate: f64,
        playing: bool,
    ) -> zbus::Result<()>;
    #[zbus(signal)]
    pub async fn lyrics_ready(emitter: &SignalEmitter<'_>, track_key: &str) -> zbus::Result<()>;
    #[zbus(signal)]
    pub async fn palette_changed(
        emitter: &SignalEmitter<'_>,
        value: HashMap<String, OwnedVariant>,
    ) -> zbus::Result<()>;
    #[zbus(signal)]
    pub async fn rhythm(
        emitter: &SignalEmitter<'_>,
        attack: bool,
        pulse: f64,
        bpm: f64,
    ) -> zbus::Result<()>;
    #[zbus(signal)]
    pub async fn spectrum(
        emitter: &SignalEmitter<'_>,
        bands: Vec<f64>,
        energy: f64,
    ) -> zbus::Result<()>;
}

pub fn now_changed_dict(now: &NowPlaying) -> HashMap<String, OwnedVariant> {
    HashMap::from([(
        "json".into(),
        variant(&serde_json::to_string(now).unwrap_or_default()),
    )])
}
