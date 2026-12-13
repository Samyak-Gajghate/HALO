//! `halo doctor`: query the daemon, never open a listener.
//! VERIFY: zbus a{sv} OwnedVariant-to-String decoding with pinned version.
use std::collections::HashMap;
use zbus::{OwnedVariant, Proxy};

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    if std::env::args().nth(1).as_deref() != Some("doctor") {
        eprintln!("usage: halo doctor");
        std::process::exit(2);
    }
    let connection = zbus::Connection::session().await?;
    let proxy = Proxy::new(
        &connection,
        "org.example.Halo1.Core",
        "/org/example/Halo1/Core",
        "org.example.Halo1.Core",
    )
    .await?;
    let result: HashMap<String, OwnedVariant> = proxy.call("Doctor", &()).await?;
    for key in ["player", "lyrics", "glow", "session"] {
        let value = result
            .get(key)
            .and_then(|v| v.try_clone().ok())
            .and_then(|v| String::try_from(v).ok())
            .unwrap_or_else(|| "unknown".into());
        println!("{key}: {value}");
    }
    Ok(())
}
