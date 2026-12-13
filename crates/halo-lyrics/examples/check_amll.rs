//! Optional live smoke test. Never print or persist the downloaded lyrics.
use halo_lyrics::{
    cache::LyricsCache,
    providers::{AmllProvider, Provider},
    resolver::{resolve, ResolveOutcome, TrackKey},
    Granularity,
};
use std::sync::Arc;
#[tokio::main(flavor = "current_thread")]
async fn main() {
    let id = std::env::args()
        .nth(1)
        .expect("Pass a public Spotify track URI");
    let p: Arc<dyn Provider> = Arc::new(AmllProvider::from_track(&id).expect("Invalid Spotify ID"));
    let key = TrackKey {
        title: "Live check".into(),
        artist: "Test".into(),
        album: "".into(),
        duration_ms: 0,
    };
    let cache = LyricsCache::open(":memory:".as_ref()).unwrap();
    let ResolveOutcome::Found(doc) = resolve(&cache, &key, &[p], 1).await.unwrap() else {
        panic!("No timed response from AMLL")
    };
    assert_eq!(doc.granularity, Granularity::Word);
    assert_eq!(doc.source, "amll");
    println!(
        "{} lines, {} timed units, {} translations, {} pronunciation lines",
        doc.lines.len(),
        doc.lines.iter().map(|l| l.words.len()).sum::<usize>(),
        doc.lines.iter().filter(|l| l.translation.is_some()).count(),
        doc.lines
            .iter()
            .filter(|l| l.romanization.is_some())
            .count()
    );
    assert!(
        matches!(resolve(&cache,&key,&[],2).await.unwrap(),ResolveOutcome::Found(hit) if hit==doc)
    );
}
