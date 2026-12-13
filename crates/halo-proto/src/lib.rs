//! Shared, transport-agnostic records. D-Bus XML is authoritative for the wire contract.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct NowPlaying {
    pub player: String,
    pub title: String,
    pub artists: Vec<String>,
    pub album: String,
    pub art_url: Option<String>,
    pub track_id: Option<String>,
    pub duration_ms: Option<u64>,
    pub playing: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ClockAnchor {
    pub position_s: f64,
    pub mono_us: i64,
    pub rate: f64,
    pub playing: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Granularity {
    Word,
    Line,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum LyricRole {
    Main,
    Background,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LyricWord {
    pub start_ms: u64,
    pub end_ms: u64,
    pub text: String,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LyricLine {
    pub start_ms: u64,
    pub end_ms: u64,
    pub text: String,
    pub role: LyricRole,
    pub voice: u8,
    pub words: Vec<LyricWord>,
    pub translation: Option<String>,
    pub romanization: Option<String>,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LyricsDoc {
    pub source: String,
    pub granularity: Granularity,
    pub language: Option<String>,
    pub lines: Vec<LyricLine>,
}

/// Roles from Design §3.1; contrast safety must be enforced by the future palette service.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Palette {
    pub bg: String,
    pub surface: String,
    pub accent: String,
    pub accent_soft: String,
    pub text_active: String,
    pub text_dim: String,
    pub glow_core: String,
    pub glow_halo: String,
}
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Spectrum {
    pub bands: Vec<f64>,
    pub energy: f64,
}

pub const DBUS_INTERFACE_XML: &str = include_str!("../dbus/org.example.Halo1.Core.xml");
