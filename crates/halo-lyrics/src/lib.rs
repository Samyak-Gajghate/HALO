pub mod cache;
pub mod lrc;
pub mod providers;
pub mod resolver;
pub use halo_proto::{Granularity, LyricLine, LyricRole, LyricWord, LyricsDoc};
pub mod ttml;
pub fn parse_synced(source: &str, input: &str) -> Result<LyricsDoc, &'static str> {
    let raw = input.trim_start_matches('\u{feff}').trim_start();
    if raw.starts_with('<') {
        ttml::parse_ttml(source, raw)
    } else {
        lrc::parse_lrc(source, raw).map_err(|_| "Expected timed LRC or TTML")
    }
}
