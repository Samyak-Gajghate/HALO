//! MPRIS scripted test fixture; supports Position always zero and late Seeked.
//! VERIFY: zbus macro APIs and MPRIS compatibility in S2 on a live session bus.
use std::{
    env,
    sync::{Arc, Mutex},
    time::Duration,
};
use zbus::interface;

#[derive(Debug, Default)]
struct State {
    position_us: i64,
    always_zero: bool,
    playing: bool,
}
struct FakeRoot;
struct FakePlayer {
    state: Arc<Mutex<State>>,
}

#[interface(name = "org.mpris.MediaPlayer2")]
impl FakeRoot {
    #[zbus(property)]
    fn can_quit(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn can_raise(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn has_track_list(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn identity(&self) -> &str {
        "Halo scripted fake player"
    }
    #[zbus(property)]
    fn supported_uri_schemes(&self) -> Vec<String> {
        vec![]
    }
    #[zbus(property)]
    fn supported_mime_types(&self) -> Vec<String> {
        vec![]
    }
}

#[interface(name = "org.mpris.MediaPlayer2.Player")]
impl FakePlayer {
    #[zbus(property)]
    fn metadata(&self) -> std::collections::HashMap<String, zbus::OwnedVariant> {
        std::collections::HashMap::from([(
            "xesam:title".into(),
            zbus::OwnedVariant::try_from(zbus::Variant::from("Halo demo")).unwrap(),
        )])
    }
    #[zbus(property)]
    fn playback_status(&self) -> String {
        if self.state.lock().expect("state poisoned").playing {
            "Playing"
        } else {
            "Paused"
        }
        .into()
    }
    #[zbus(property)]
    fn position(&self) -> i64 {
        let s = self.state.lock().expect("state poisoned");
        if s.always_zero {
            0
        } else {
            s.position_us
        }
    }
    #[zbus(property)]
    fn rate(&self) -> f64 {
        1.0
    }
    #[zbus(property)]
    fn minimum_rate(&self) -> f64 {
        1.0
    }
    #[zbus(property)]
    fn maximum_rate(&self) -> f64 {
        1.0
    }
    #[zbus(property)]
    fn volume(&self) -> f64 {
        1.0
    }
    #[zbus(property)]
    fn can_control(&self) -> bool {
        true
    }
    #[zbus(property)]
    fn can_play(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn can_pause(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn can_seek(&self) -> bool {
        true
    }
    #[zbus(property)]
    fn can_go_next(&self) -> bool {
        false
    }
    #[zbus(property)]
    fn can_go_previous(&self) -> bool {
        false
    }
    #[zbus(signal)]
    async fn seeked(
        emitter: &zbus::object_server::SignalEmitter<'_>,
        position: i64,
    ) -> zbus::Result<()>;
}

fn script_line(state: &mut State, line: &str) -> Result<Option<i64>, String> {
    let parts = line.split_whitespace().collect::<Vec<_>>();
    match parts.as_slice() {
        ["play"] => {
            state.playing = true;
            Ok(None)
        }
        ["pause"] => {
            state.playing = false;
            Ok(None)
        }
        ["zero", "on"] => {
            state.always_zero = true;
            Ok(None)
        }
        ["zero", "off"] => {
            state.always_zero = false;
            Ok(None)
        }
        ["position", value] => {
            state.position_us = value.parse().map_err(|_| "invalid position")?;
            Ok(None)
        }
        ["seeked", value] => {
            let v = value.parse().map_err(|_| "invalid seek")?;
            state.position_us = v;
            Ok(Some(v))
        }
        _ => Err(format!("unknown script command: {line}")),
    }
}

#[tokio::main] // VERIFY: tokio macro and crate dependency, if approved for fake-player.
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let filename = env::args().nth(1).ok_or("usage: halo-fake-player SCRIPT")?;
    let script = std::fs::read_to_string(filename)?;
    let state = Arc::new(Mutex::new(State::default()));
    // VERIFY: zbus sharing one object instance across two MPRIS interfaces is version-dependent.
    let connection = zbus::connection::Builder::session()
        .name("org.mpris.MediaPlayer2.halo_fake")
        .serve_at("/org/mpris/MediaPlayer2", FakeRoot)
        .serve_at(
            "/org/mpris/MediaPlayer2",
            FakePlayer {
                state: state.clone(),
            },
        )
        .build()
        .await?;
    let emitter = zbus::object_server::SignalEmitter::new(&connection, "/org/mpris/MediaPlayer2")?;
    for cmd in script
        .lines()
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.starts_with('#'))
    {
        if let Some(ms) = cmd.strip_prefix("sleep ") {
            tokio::time::sleep(Duration::from_millis(ms.parse()?)).await;
        } else {
            let seek = {
                let mut s = state.lock().map_err(|_| "state poisoned")?;
                script_line(&mut s, cmd)?
            };
            if let Some(pos) = seek {
                FakePlayer::seeked(&emitter, pos).await?;
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn scripted_zero_and_seek() {
        let mut s = State::default();
        assert_eq!(script_line(&mut s, "zero on").unwrap(), None);
        assert_eq!(script_line(&mut s, "position 1000000").unwrap(), None);
        assert_eq!(
            script_line(&mut s, "seeked 7000000").unwrap(),
            Some(7000000)
        );
        assert!(s.always_zero);
    }
}
