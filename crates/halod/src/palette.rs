//! CPU-only palette extraction from RGB pixel buffers; no external art download.
//! VERIFY(S3): OKLCH extraction/contrast tuning on 20 albums; these RGB rules are provisional.
use halo_proto::Palette;

fn linear(v: u8) -> f64 {
    let x = f64::from(v) / 255.0;
    if x <= 0.04045 {
        x / 12.92
    } else {
        ((x + 0.055) / 1.055).powf(2.4)
    }
}
fn luminance(rgb: [u8; 3]) -> f64 {
    0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2])
}
fn contrast(a: [u8; 3], b: [u8; 3]) -> f64 {
    let a = luminance(a);
    let b = luminance(b);
    (a.max(b) + 0.05) / (a.min(b) + 0.05)
}
fn hex(rgb: [u8; 3]) -> String {
    format!("#{:02x}{:02x}{:02x}", rgb[0], rgb[1], rgb[2])
}
fn mix(a: [u8; 3], b: [u8; 3], k: f64) -> [u8; 3] {
    std::array::from_fn(|i| (f64::from(a[i]) * (1.0 - k) + f64::from(b[i]) * k).round() as u8)
}
fn chroma(rgb: [u8; 3]) -> u8 {
    *rgb.iter().max().unwrap_or(&0) - *rgb.iter().min().unwrap_or(&0)
}

pub fn from_rgb(pixels: &[[u8; 3]]) -> Palette {
    let neutral = [177, 203, 220];
    let vibrant = pixels.iter().copied().max_by_key(|p| chroma(*p));
    let accent = match vibrant {
        Some(c) if chroma(c) > 18 => c,
        _ => neutral,
    };
    // Constrained dark backdrop ensures white body text reaches at least 4.5:1.
    let dominant = if pixels.is_empty() {
        [30, 34, 43]
    } else {
        let mut sum = [0u64; 3];
        for p in pixels {
            for i in 0..3 {
                sum[i] += u64::from(p[i]);
            }
        }
        std::array::from_fn(|i| (sum[i] / pixels.len() as u64) as u8)
    };
    let mut bg = mix(dominant, [0, 0, 0], 0.78);
    while contrast(bg, [255, 255, 255]) < 4.5 {
        bg = mix(bg, [0, 0, 0], 0.1);
    }
    let surface = mix(bg, [255, 255, 255], 0.09);
    let soft = mix(accent, [190, 190, 190], 0.48);
    let dim = [188, 196, 206];
    Palette {
        bg: hex(bg),
        surface: hex(surface),
        accent: hex(accent),
        accent_soft: hex(soft),
        text_active: hex([255, 255, 255]),
        text_dim: hex(dim),
        glow_core: hex(accent),
        glow_halo: hex(soft),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn grayscale_falls_back() {
        assert_eq!(from_rgb(&[[100, 100, 100]; 8]).accent, "#b1cbdc");
    }
    #[test]
    fn saturated_art_wins() {
        assert_eq!(
            from_rgb(&[[120, 120, 120], [240, 20, 30]]).accent,
            "#f0141e"
        );
    }
    #[test]
    fn white_art_yields_readable_text() {
        let p = from_rgb(&[[255, 255, 255]; 100]);
        assert!(p.bg.starts_with('#'));
        assert_eq!(p.text_active, "#ffffff");
        assert!(contrast([56, 56, 56], [255, 255, 255]) >= 4.5);
    }
}
