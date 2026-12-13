//! Provider boundary; actual HTTP endpoints need independent verification.
use crate::resolver::TrackKey;
use std::{future::Future, pin::Pin, sync::Mutex};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ProviderError {
    Unverified(String),
    Failed(String),
}
pub type ProviderFuture<'a> =
    Pin<Box<dyn Future<Output = Result<Option<String>, ProviderError>> + Send + 'a>>;

pub trait Provider: Send + Sync {
    fn id(&self) -> &'static str;
    fn fetch<'a>(&'a self, key: &'a TrackKey) -> ProviderFuture<'a>;
}

pub struct LrclibProvider;
impl Provider for LrclibProvider {
    fn id(&self) -> &'static str {
        "lrclib"
    }

    fn fetch<'a>(&'a self, key: &'a TrackKey) -> ProviderFuture<'a> {
        Box::pin(async move {
            // VERIFY: provider rate limits, attribution and redistribution
            // requirements before release (spikes S4/S5).
            const ENDPOINT: &str = "https://lrclib.net/api/search";
            const MAX_RESPONSE_BYTES: usize = 1024 * 1024;

            let client = reqwest::Client::builder()
                .timeout(std::time::Duration::from_millis(1500))
                .build()
                .map_err(|e| ProviderError::Failed(e.to_string()))?;

            let response = client
                .get(ENDPOINT)
                .header("User-Agent", "Halo/0.0.0 (local development)")
                .query(&[
                    ("track_name", key.title.as_str()),
                    ("artist_name", key.artist.as_str()),
                ])
                .send()
                .await
                .map_err(|e| ProviderError::Failed(e.to_string()))?
                .error_for_status()
                .map_err(|e| ProviderError::Failed(e.to_string()))?;

            if response
                .content_length()
                .is_some_and(|size| size > MAX_RESPONSE_BYTES as u64)
            {
                return Err(ProviderError::Failed(
                    "LRCLIB response exceeds size limit".into(),
                ));
            }

            let mut response = response;
            let mut bytes = Vec::new();
            while let Some(chunk) = response
                .chunk()
                .await
                .map_err(|e| ProviderError::Failed(e.to_string()))?
            {
                if chunk.len() > MAX_RESPONSE_BYTES.saturating_sub(bytes.len()) {
                    return Err(ProviderError::Failed(
                        "LRCLIB response exceeds size limit".into(),
                    ));
                }
                bytes.extend_from_slice(&chunk);
            }

            let records: serde_json::Value =
                serde_json::from_slice(&bytes).map_err(|e| ProviderError::Failed(e.to_string()))?;

            let records = records
                .as_array()
                .ok_or_else(|| ProviderError::Failed("Unexpected LRCLIB response".into()))?;

            Ok(records
                .iter()
                .filter(|record| {
                    record["artistName"]
                        .as_str()
                        .is_some_and(|artist| artist.eq_ignore_ascii_case(&key.artist))
                })
                .filter(|record| {
                    record["trackName"]
                        .as_str()
                        .is_some_and(|title| title.eq_ignore_ascii_case(&key.title))
                })
                .filter(|record| {
                    key.duration_ms == 0
                        || record["duration"]
                            .as_f64()
                            .is_none_or(|s| key.duration_matches((s * 1000.0).round() as u64))
                })
                .find_map(|record| {
                    record["syncedLyrics"]
                        .as_str()
                        .filter(|lyrics| !lyrics.trim().is_empty())
                        .map(str::to_owned)
                }))
        })
    }
}

pub struct MockProvider {
    response: Mutex<Result<Option<String>, ProviderError>>,
}
impl MockProvider {
    pub fn new(response: Result<Option<String>, ProviderError>) -> Self {
        Self {
            response: Mutex::new(response),
        }
    }
}
impl Provider for MockProvider {
    fn id(&self) -> &'static str {
        "mock"
    }
    fn fetch<'a>(&'a self, _key: &'a TrackKey) -> ProviderFuture<'a> {
        Box::pin(async { self.response.lock().expect("mock mutex poisoned").clone() })
    }
}

pub struct AmllProvider(String);
impl AmllProvider {
    pub fn from_track(track: &str) -> Option<Self> {
        let id = track
            .strip_prefix("/com/spotify/track/")
            .or_else(|| track.strip_prefix("spotify:track:"))
            .or_else(|| {
                track
                    .strip_prefix("https://open.spotify.com/track/")
                    .map(|s| s.split('?').next().unwrap_or(""))
            })?;
        (id.len() == 22 && id.bytes().all(|b| b.is_ascii_alphanumeric()))
            .then(|| Self(id.to_owned()))
    }
}
impl Provider for AmllProvider {
    fn id(&self) -> &'static str {
        "amll"
    }
    fn fetch<'a>(&'a self, _: &'a TrackKey) -> ProviderFuture<'a> {
        Box::pin(async move {
            let fail = |e: reqwest::Error| ProviderError::Failed(e.without_url().to_string());
            let url=format!("https://raw.githubusercontent.com/amll-dev/amll-ttml-db/main/spotify-lyrics/{}.ttml",self.0);
            let mut response = reqwest::Client::builder()
                .redirect(reqwest::redirect::Policy::none())
                .timeout(std::time::Duration::from_millis(1500))
                .build()
                .map_err(fail)?
                .get(url)
                .header("User-Agent", "Halo/0.1 (Linux lyrics preview)")
                .send()
                .await
                .map_err(fail)?;
            if response.status() == reqwest::StatusCode::NOT_FOUND {
                return Ok(None);
            }
            response.error_for_status_ref().map_err(fail)?;
            let mut body = Vec::new();
            while let Some(chunk) = response.chunk().await.map_err(fail)? {
                if body.len() + chunk.len() > 524288 {
                    return Err(ProviderError::Failed("TTML too large".into()));
                }
                body.extend_from_slice(&chunk);
            }
            String::from_utf8(body)
                .map(Some)
                .map_err(|_| ProviderError::Failed("Invalid UTF-8".into()))
        })
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn spotify_only() {
        assert!(AmllProvider::from_track("/com/spotify/track/0096wJntoqxtkmSXMn55Pr").is_some());
        for s in [
            "spotify:track:../etc",
            "/com/spotify/episode/0096wJntoqxtkmSXMn55Pr",
            "https://example.org/track/0096wJntoqxtkmSXMn55Pr",
        ] {
            assert!(AmllProvider::from_track(s).is_none());
        }
    }
}
