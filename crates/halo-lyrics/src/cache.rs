//! SQLite positive and negative cache. Caller supplies Unix time seconds.
use halo_proto::LyricsDoc;
use rusqlite::{params, Connection, OptionalExtension};
use std::path::Path;

pub const NEGATIVE_TTL_SECONDS: i64 = 24 * 60 * 60;

#[derive(Debug, PartialEq)]
pub enum CacheResult {
    Hit(LyricsDoc),
    Miss,
    Absent,
}

pub struct LyricsCache {
    conn: Connection,
}
impl LyricsCache {
    pub(crate) fn begin_update(&self) -> rusqlite::Result<rusqlite::Transaction<'_>> {
        rusqlite::Transaction::new_unchecked(&self.conn, rusqlite::TransactionBehavior::Immediate)
    }
    pub fn open(path: &Path) -> Result<Self, rusqlite::Error> {
        let conn = Connection::open(path)?;
        conn.execute_batch("CREATE TABLE IF NOT EXISTS lyrics_cache (key TEXT PRIMARY KEY NOT NULL, document TEXT, negative_expires_at INTEGER);")?;
        Ok(Self { conn })
    }
    pub fn get(&self, key: &str, now_s: i64) -> Result<CacheResult, Box<dyn std::error::Error>> {
        let row: Option<(Option<String>, Option<i64>)> = self
            .conn
            .query_row(
                "SELECT document, negative_expires_at FROM lyrics_cache WHERE key = ?1",
                params![key],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        Ok(match row {
            Some((Some(json), _)) => CacheResult::Hit(serde_json::from_str(&json)?),
            Some((None, Some(expires))) if expires > now_s => CacheResult::Miss,
            _ => CacheResult::Absent,
        })
    }
    pub fn forget(&self, key: &str) -> rusqlite::Result<()> {
        self.conn
            .execute("DELETE FROM lyrics_cache WHERE key=?1", params![key])?;
        Ok(())
    }
    pub fn store_hit(&self, key: &str, doc: &LyricsDoc) -> Result<(), Box<dyn std::error::Error>> {
        let json = serde_json::to_string(doc)?;
        self.conn.execute("INSERT OR REPLACE INTO lyrics_cache (key, document, negative_expires_at) VALUES (?1, ?2, NULL)", params![key, json])?;
        Ok(())
    }
    pub fn store_miss(&self, key: &str, now_s: i64) -> Result<(), rusqlite::Error> {
        self.conn.execute("INSERT OR REPLACE INTO lyrics_cache (key, document, negative_expires_at) VALUES (?1, NULL, ?2)",
            params![key, now_s.saturating_add(NEGATIVE_TTL_SECONDS)])?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn expires_negative_cache() {
        let cache = LyricsCache::open(Path::new(":memory:")).unwrap();
        cache.store_miss("track", 10).unwrap();
        assert_eq!(cache.get("track", 11).unwrap(), CacheResult::Miss);
        assert_eq!(
            cache.get("track", 10 + NEGATIVE_TTL_SECONDS).unwrap(),
            CacheResult::Absent
        );
    }
    #[test]
    fn cached_document_round_trip() {
        let cache = LyricsCache::open(Path::new(":memory:")).unwrap();
        let doc = crate::lrc::parse_lrc("test", "[00:01.00]hello").unwrap();
        cache.store_hit("track", &doc).unwrap();
        assert_eq!(cache.get("track", 5).unwrap(), CacheResult::Hit(doc));
    }
}
