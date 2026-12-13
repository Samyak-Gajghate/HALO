//! Cache-first resolution; concurrent provider queries have a 1.5 s timeout.
use crate::{
    cache::{CacheResult, LyricsCache},
    parse_synced,
    providers::Provider,
};
use halo_proto::LyricsDoc;
use std::{sync::Arc, time::Duration};

pub const PROVIDER_TIMEOUT_MS: u64 = 1_500;
pub const DURATION_TOLERANCE_MS: u64 = 2_000;

#[derive(Debug, Clone)]
pub struct TrackKey {
    pub artist: String,
    pub title: String,
    pub album: String,
    pub duration_ms: u64,
}
impl TrackKey {
    pub fn normalized(&self) -> String {
        // VERIFY: normalization/case folding should be revisited for Unicode and metadata variants.
        format!(
            "{}|{}|{}|{}",
            self.artist.trim().to_lowercase(),
            self.title.trim().to_lowercase(),
            self.album.trim().to_lowercase(),
            self.duration_ms / 2_000
        )
    }
    pub fn duration_matches(&self, candidate_ms: u64) -> bool {
        self.duration_ms.abs_diff(candidate_ms) <= DURATION_TOLERANCE_MS
    }
}

#[derive(Debug)]
pub enum ResolveOutcome {
    Found(LyricsDoc),
    NotFound,
    ProviderUnavailable,
}

pub async fn resolve(
    cache: &LyricsCache,
    key: &TrackKey,
    providers: &[Arc<dyn Provider>],
    now_s: i64,
) -> Result<ResolveOutcome, Box<dyn std::error::Error>> {
    let lookup = key.normalized();
    let amll_miss = format!("amll-miss:{lookup}");
    let upgrade = providers.iter().any(|p| p.id() == "amll")
        && !matches!(cache.get(&amll_miss, now_s)?, CacheResult::Miss);
    let mut upgrade_only = false;
    match cache.get(&lookup, now_s)? {
        CacheResult::Hit(doc)
            if upgrade
                && doc.source == "lrclib"
                && doc.granularity == halo_proto::Granularity::Line =>
        {
            upgrade_only = true
        }
        CacheResult::Miss if upgrade => upgrade_only = true,
        CacheResult::Hit(doc) => return Ok(ResolveOutcome::Found(doc)),
        CacheResult::Miss => return Ok(ResolveOutcome::NotFound),
        CacheResult::Absent => {}
    }
    let mut tasks = tokio::task::JoinSet::new();
    for provider in providers {
        if (upgrade_only && provider.id() != "amll") || (!upgrade && provider.id() == "amll") {
            continue;
        }
        let provider = Arc::clone(provider);
        let track = key.clone();
        tasks.spawn(async move {
            let source = provider.id();
            let result = tokio::time::timeout(
                Duration::from_millis(PROVIDER_TIMEOUT_MS),
                provider.fetch(&track),
            )
            .await;
            (source, result)
        });
    }
    let mut had_successful_query = false;
    let mut missing_amll = false;
    let mut candidate: Option<LyricsDoc> = None;
    while let Some(result) = tasks.join_next().await {
        if let Ok((source, Ok(Ok(body)))) = result {
            if source == "amll" {
                missing_amll = body.is_none();
            } else if body.is_none() {
                had_successful_query = true;
            }
            if let Some(raw) = body {
                if let Ok(doc) = parse_synced(source, &raw) {
                    if source == "amll"
                        && key.duration_ms > 0
                        && doc.lines.last().is_some_and(|l| {
                            l.start_ms > key.duration_ms.saturating_add(DURATION_TOLERANCE_MS)
                        })
                    {
                        continue;
                    }
                    let score = |d: &LyricsDoc| {
                        (
                            d.granularity == halo_proto::Granularity::Word,
                            d.source == "amll",
                        )
                    };
                    if candidate
                        .as_ref()
                        .is_none_or(|prev| score(&doc) > score(prev))
                    {
                        candidate = Some(doc);
                    }
                }
            }
        }
    }
    // Local imports can finish while the provider is in flight.
    let transaction = cache.begin_update()?;
    if missing_amll {
        cache.store_miss(&amll_miss, now_s)?;
    }
    if let CacheResult::Hit(doc) = cache.get(&lookup, now_s)? {
        if doc.source != "lrclib"
            || doc.granularity == halo_proto::Granularity::Word
            || !candidate
                .as_ref()
                .is_some_and(|d| d.granularity == halo_proto::Granularity::Word)
        {
            transaction.commit()?;
            return Ok(ResolveOutcome::Found(doc));
        }
    }
    if let Some(doc) = candidate {
        cache.store_hit(&lookup, &doc)?;
        transaction.commit()?;
        Ok(ResolveOutcome::Found(doc))
    } else if missing_amll && !had_successful_query {
        transaction.commit()?;
        Ok(ResolveOutcome::NotFound)
    } else if had_successful_query {
        cache.store_miss(&lookup, now_s)?;
        transaction.commit()?;
        Ok(ResolveOutcome::NotFound)
    } else {
        Ok(ResolveOutcome::ProviderUnavailable)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::providers::{MockProvider, ProviderError};
    fn key() -> TrackKey {
        TrackKey {
            artist: " Artist ".into(),
            title: "Song".into(),
            album: "Album".into(),
            duration_ms: 190_000,
        }
    }
    #[tokio::test]
    async fn mock_provider_then_cache() {
        let cache = LyricsCache::open(std::path::Path::new(":memory:")).unwrap();
        let providers: Vec<Arc<dyn Provider>> = vec![Arc::new(MockProvider::new(Ok(Some(
            "[00:01.00]hello".into(),
        ))))];
        assert!(matches!(
            resolve(&cache, &key(), &providers, 1).await.unwrap(),
            ResolveOutcome::Found(_)
        ));
        assert!(matches!(
            resolve(&cache, &key(), &[], 2).await.unwrap(),
            ResolveOutcome::Found(_)
        ));
    }
    #[tokio::test]
    async fn miss_is_negatively_cached() {
        let cache = LyricsCache::open(std::path::Path::new(":memory:")).unwrap();
        let providers: Vec<Arc<dyn Provider>> = vec![Arc::new(MockProvider::new(Ok(None)))];
        assert!(matches!(
            resolve(&cache, &key(), &providers, 1).await.unwrap(),
            ResolveOutcome::NotFound
        ));
        assert!(matches!(
            resolve(&cache, &key(), &[], 2).await.unwrap(),
            ResolveOutcome::NotFound
        ));
    }
    #[tokio::test]
    async fn unverified_endpoint_does_not_poison_negative_cache() {
        let cache = LyricsCache::open(std::path::Path::new(":memory:")).unwrap();
        let providers: Vec<Arc<dyn Provider>> = vec![Arc::new(MockProvider::new(Err(
            ProviderError::Unverified("test".into()),
        )))];
        assert!(matches!(
            resolve(&cache, &key(), &providers, 1).await.unwrap(),
            ResolveOutcome::ProviderUnavailable
        ));
        assert_eq!(
            cache.get(&key().normalized(), 2).unwrap(),
            CacheResult::Absent
        );
    }
    struct Words(Option<&'static str>);
    impl Provider for Words {
        fn id(&self) -> &'static str {
            "amll"
        }
        fn fetch<'a>(&'a self, _: &'a TrackKey) -> crate::providers::ProviderFuture<'a> {
            Box::pin(async move {
                tokio::task::yield_now().await;
                Ok(self.0.map(str::to_owned))
            })
        }
    }

    #[tokio::test]
    async fn words_win_even_when_line_provider_finishes_first() {
        let cache = LyricsCache::open(":memory:".as_ref()).unwrap();
        let online: Vec<Arc<dyn Provider>> = vec![
            Arc::new(MockProvider::new(Ok(Some("[00:01]early".into())))),
            Arc::new(Words(Some(include_str!("../tests/fixtures/voices.ttml")))),
        ];
        assert!(
            matches!(resolve(&cache,&key(),&online,1).await.unwrap(),ResolveOutcome::Found(d) if d.source=="amll")
        );
    }
    #[tokio::test]
    async fn upgrade_cached_line_preserve_import() {
        let cache = LyricsCache::open(":memory:".as_ref()).unwrap();
        let online: Vec<Arc<dyn Provider>> = vec![Arc::new(Words(Some(include_str!(
            "../tests/fixtures/voices.ttml"
        ))))];
        for (source, expected) in [("lrclib", "amll"), ("local", "local")] {
            cache
                .store_hit(
                    &key().normalized(),
                    &parse_synced(source, "[00:01]keep").unwrap(),
                )
                .unwrap();
            assert!(
                matches!(resolve(&cache,&key(),&online,1).await.unwrap(),ResolveOutcome::Found(d) if d.source==expected)
            );
        }
    }
    #[tokio::test]
    async fn amll_absence_does_not_block_later_line_provider() {
        let cache = LyricsCache::open(":memory:".as_ref()).unwrap();
        let only: Vec<Arc<dyn Provider>> = vec![Arc::new(Words(None))];
        assert!(matches!(
            resolve(&cache, &key(), &only, 1).await.unwrap(),
            ResolveOutcome::NotFound
        ));
        let lines: Vec<Arc<dyn Provider>> =
            vec![Arc::new(MockProvider::new(Ok(Some("[00:01]line".into()))))];
        assert!(
            matches!(resolve(&cache,&key(),&lines,2).await.unwrap(),ResolveOutcome::Found(d) if d.lines[0].text=="line")
        );
    }
}
