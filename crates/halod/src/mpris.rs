//! Discover players over MPRIS. Subscribe to seeks only for the selected player.
use halo_proto::NowPlaying;
use std::collections::HashMap;
use zbus::{Connection, OwnedVariant, Proxy};

#[derive(Debug, Clone, PartialEq)]
pub struct Observation {
    pub track: NowPlaying,
    pub position_ms: Option<f64>,
    pub rate: f64,
}

fn take_string(map: &mut HashMap<String, OwnedVariant>, key: &str) -> Option<String> {
    map.remove(key).and_then(|v| String::try_from(v).ok())
}
fn take_artists(map: &mut HashMap<String, OwnedVariant>) -> Vec<String> {
    map.remove("xesam:artist")
        .and_then(|v| Vec::<String>::try_from(v).ok())
        .unwrap_or_default()
}
fn take_duration(map: &mut HashMap<String, OwnedVariant>) -> Option<u64> {
    map.remove("mpris:length")
        .and_then(|v| i64::try_from(v).ok())
        .and_then(|v| u64::try_from(v).ok())
        .map(|us| us / 1_000)
}

fn normalise(
    player: String,
    playing: bool,
    mut metadata: HashMap<String, OwnedVariant>,
) -> NowPlaying {
    let title = take_string(&mut metadata, "xesam:title").unwrap_or_default();
    let artists = take_artists(&mut metadata);
    let album = take_string(&mut metadata, "xesam:album").unwrap_or_default();
    let art_url = take_string(&mut metadata, "mpris:artUrl");
    let track_id = metadata
        .remove("mpris:trackid")
        .and_then(|v| zbus::OwnedObjectPath::try_from(v).ok())
        .map(|v| v.to_string());
    let track_id = take_string(&mut metadata, "xesam:url")
        .filter(|url| halo_lyrics::providers::AmllProvider::from_track(url).is_some())
        .map(|url| url.split('?').next().unwrap_or("").to_string())
        .or(track_id);
    let duration_ms = take_duration(&mut metadata);
    NowPlaying {
        player,
        title,
        artists,
        album,
        art_url,
        track_id,
        duration_ms,
        playing,
    }
}

pub async fn seeks(
    conn: &Connection,
    name: &str,
) -> zbus::Result<zbus::proxy::SignalStream<'static>> {
    Proxy::new(
        conn,
        name,
        "/org/mpris/MediaPlayer2",
        "org.mpris.MediaPlayer2.Player",
    )
    .await?
    .receive_signal("Seeked")
    .await
}

pub async fn scan(
    conn: &Connection,
    excluded: &[String],
) -> Result<Vec<Observation>, Box<dyn std::error::Error>> {
    let dbus = zbus::fdo::DBusProxy::new(conn).await?;
    let names = dbus.list_names().await?;
    let mut players = Vec::new();
    for name in names {
        let bus_name = name.to_string();
        let Some(id) = bus_name.strip_prefix("org.mpris.MediaPlayer2.") else {
            continue;
        };
        let family = id.split('.').next().unwrap_or_default();
        if excluded.iter().any(|item| item == family) {
            continue;
        }
        let proxy = match Proxy::new(
            conn,
            bus_name.as_str(),
            "/org/mpris/MediaPlayer2",
            "org.mpris.MediaPlayer2.Player",
        )
        .await
        {
            Ok(p) => p,
            Err(_) => continue,
        };
        let status: String = match proxy.get_property("PlaybackStatus").await {
            Ok(s) => s,
            Err(_) => continue,
        };
        let metadata: HashMap<String, OwnedVariant> =
            proxy.get_property("Metadata").await.unwrap_or_default();
        let rate: f64 = proxy.get_property("Rate").await.unwrap_or(1.0);
        let position: Option<i64> = proxy.get_property("Position").await.ok();
        let track = normalise(bus_name.clone(), status == "Playing", metadata);
        players.push(Observation {
            track,
            position_ms: position.and_then(|v| {
                if v >= 0 {
                    Some(v as f64 / 1_000.0)
                } else {
                    None
                }
            }),
            rate,
        });
    }
    Ok(players)
}

pub fn choose_active<'a>(
    players: &'a [Observation],
    last_active: Option<&str>,
) -> Option<&'a Observation> {
    players
        .iter()
        .filter(|p| p.track.playing)
        .find(|p| Some(p.track.player.as_str()) == last_active)
        .or_else(|| players.iter().find(|p| p.track.playing))
        .or_else(|| {
            players
                .iter()
                .find(|p| Some(p.track.player.as_str()) == last_active)
        })
        .or_else(|| players.first())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn selects_playing_before_paused() {
        let mk = |player: &str, playing| Observation {
            track: NowPlaying {
                player: player.into(),
                title: String::new(),
                artists: vec![],
                album: String::new(),
                art_url: None,
                track_id: None,
                duration_ms: None,
                playing,
            },
            position_ms: None,
            rate: 1.0,
        };
        let players = [mk("old", false), mk("new", true)];
        assert_eq!(
            choose_active(&players, Some("old")).unwrap().track.player,
            "new"
        );
    }
}
