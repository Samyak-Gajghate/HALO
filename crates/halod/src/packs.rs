//! Validate an unpacked Style Pack. Archive extraction is intentionally not implemented.
use serde::Deserialize;
use std::{
    fs,
    path::{Component, Path},
};

pub const MAX_PACK_BYTES: u64 = 5 * 1024 * 1024;
pub const MIN_TEXT_CONTRAST: f64 = 4.5;
pub const MAX_PULSES_PER_SECOND: f64 = 3.0;
pub const MIN_THICKNESS: f64 = 0.01;
pub const MAX_THICKNESS: f64 = 0.08;

#[derive(Debug, Deserialize)]
pub struct PackManifest {
    pub schema: u32,
    pub id: String,
    pub name: String,
    pub version: String,
    pub author: String,
    pub license: String,
    pub lyrics: Lyrics,
    pub colors: Colors,
    pub glow: Glow,
    pub spotify: Option<Spotify>,
}
#[derive(Debug, Deserialize)]
pub struct Lyrics {
    pub css: String,
    pub font: String,
    pub active_scale: f64,
    pub dim_opacity: f64,
    pub word_fill: String,
}
#[derive(Debug, Deserialize)]
pub struct Colors {
    pub accent_source: String,
    pub min_text_contrast: f64,
}
#[derive(Debug, Deserialize)]
pub struct Glow {
    pub edges: Vec<String>,
    pub thickness: f64,
    pub core: f64,
    pub halo: f64,
    pub audio_mapping: String,
    pub idle: String,
}
#[derive(Debug, Deserialize)]
pub struct Spotify {
    pub spicetify_theme: String,
    pub color_scheme: String,
}

impl PackManifest {
    pub fn clamp_numbers(&mut self) {
        // VERIFY: provisional global active-scale and intensity bounds; S3 design testing.
        self.lyrics.active_scale = clamp(self.lyrics.active_scale, 0.5, 3.0);
        self.lyrics.dim_opacity = clamp(self.lyrics.dim_opacity, 0.0, 1.0);
        self.colors.min_text_contrast =
            clamp(self.colors.min_text_contrast, MIN_TEXT_CONTRAST, 21.0);
        self.glow.thickness = clamp(self.glow.thickness, MIN_THICKNESS, MAX_THICKNESS);
        self.glow.core = clamp(self.glow.core, 0.0, 1.0);
        self.glow.halo = clamp(self.glow.halo, 0.0, 1.0);
    }
}
fn clamp(x: f64, min: f64, max: f64) -> f64 {
    if x.is_finite() {
        x.clamp(min, max)
    } else {
        min
    }
}
fn safe_relative(path: &str) -> bool {
    let p = Path::new(path);
    !p.as_os_str().is_empty() && p.components().all(|c| matches!(c, Component::Normal(_)))
}

pub fn sanitize_css(css: &str) -> Result<(), &'static str> {
    // VERIFY: complete CSS tokenization and safe relative assets need a reviewed parser.
    // Conservative deny-all URL/import policy also prohibits remote URLs and imports.
    let flat = css.to_ascii_lowercase();
    if flat.contains("@import")
        || flat.contains("url(")
        || flat.contains("\\")
        || flat.contains("expression(")
        || flat.contains("@namespace")
        || flat.contains("/*")
        || flat.contains("<!--")
    {
        return Err("CSS contains a forbidden import, URL, escape or token");
    }
    Ok(())
}

pub fn validate_directory(path: &Path) -> Result<PackManifest, String> {
    let mut total = 0_u64;
    let mut stack = vec![path.to_path_buf()];
    while let Some(dir) = stack.pop() {
        for item in fs::read_dir(&dir).map_err(|e| e.to_string())? {
            let entry = item.map_err(|e| e.to_string())?;
            let ty = entry.file_type().map_err(|e| e.to_string())?;
            if ty.is_symlink() {
                return Err("symlinks prohibited".into());
            }
            if ty.is_dir() {
                stack.push(entry.path());
                continue;
            }
            if !ty.is_file() {
                return Err("special files prohibited".into());
            }
            let ext = entry
                .path()
                .extension()
                .and_then(|s| s.to_str())
                .unwrap_or("")
                .to_ascii_lowercase();
            if !matches!(ext.as_str(), "toml" | "css" | "png" | "webp" | "woff2") {
                return Err(format!("prohibited file type: {ext}"));
            }
            total = total.saturating_add(entry.metadata().map_err(|e| e.to_string())?.len());
            if total > MAX_PACK_BYTES {
                return Err("pack exceeds 5 MiB".into());
            }
            if ext == "svg" {
                // VERIFY: S5 audited SVG sanitizer; reject rather than ship unsafe SVG parsing.
                return Err("SVG sanitiser not verified".into());
            }
            if ext == "css" {
                let css = fs::read_to_string(entry.path()).map_err(|e| e.to_string())?;
                sanitize_css(&css).map_err(str::to_string)?;
            }
        }
    }
    let raw = fs::read_to_string(path.join("pack.toml")).map_err(|e| e.to_string())?;
    let mut manifest: PackManifest = toml::from_str(&raw).map_err(|e| e.to_string())?;
    if manifest.schema != 1 {
        return Err("unsupported schema".into());
    }
    if manifest.id.is_empty()
        || !manifest
            .id
            .bytes()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
    {
        return Err("invalid pack ID".into());
    }
    if !safe_relative(&manifest.lyrics.css) || !path.join(&manifest.lyrics.css).is_file() {
        return Err("invalid CSS path".into());
    }
    if !manifest
        .glow
        .edges
        .iter()
        .all(|e| matches!(e.as_str(), "top" | "bottom" | "left" | "right"))
    {
        return Err("invalid glow edge".into());
    }
    manifest.clamp_numbers();
    Ok(manifest)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reject_remote_urls_imports_and_obfuscation() {
        for css in [
            "@import 'https://evil';",
            "x {background:url(https://evil)}",
            "x {background:URL(file:///etc/passwd)}",
            "x { a: \\75rl(thing) }",
        ] {
            assert!(sanitize_css(css).is_err());
        }
    }
    #[test]
    fn allow_plain_css() {
        assert!(sanitize_css(".line { color: #fff; opacity: .4; }").is_ok());
    }
    #[test]
    fn numeric_limits() {
        let mut pack: PackManifest =
            toml::from_str(include_str!("../../../packs/aurora/pack.toml")).unwrap();
        pack.glow.thickness = 99.0;
        pack.colors.min_text_contrast = 0.0;
        pack.lyrics.dim_opacity = f64::NAN;
        pack.clamp_numbers();
        assert_eq!(pack.glow.thickness, MAX_THICKNESS);
        assert_eq!(pack.colors.min_text_contrast, MIN_TEXT_CONTRAST);
        assert_eq!(pack.lyrics.dim_opacity, 0.0);
    }
    #[test]
    fn sample_pack_valid() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packs/aurora");
        let pack = validate_directory(&dir).unwrap();
        assert_eq!(pack.id, "aurora");
    }
}
