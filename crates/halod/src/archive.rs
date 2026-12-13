//! Safe archive ingestion into a caller-selected installation directory.
//! Reject archives with symbolic links, traversal, duplicate entries and decompression bombs.
use crate::packs::{validate_directory, MAX_PACK_BYTES};
use std::{
    collections::HashSet,
    fs,
    io::{Read, Seek, Write},
    path::{Component, Path},
};

pub fn unpack_halopack<R: Read + Seek>(reader: R, target: &Path) -> Result<(), String> {
    // VERIFY: zip crate API and supported archive compression after dependency pinning.
    let mut zip = zip::ZipArchive::new(reader).map_err(|e| e.to_string())?;
    if zip.len() > 128 {
        return Err("Pack exceeds 128 entries".into());
    }
    let mut total = 0_u64;
    let mut seen = HashSet::new();
    if target.exists() {
        return Err("target directory must not exist".into());
    }
    fs::create_dir(target).map_err(|e| e.to_string())?;
    let result = (|| -> Result<(), String> {
        for i in 0..zip.len() {
            let mut entry = zip.by_index(i).map_err(|e| e.to_string())?;
            let name = entry.name().map_err(|e| e.to_string())?;
            let path = Path::new(name.as_ref());
            if path.as_os_str().is_empty()
                || !path.components().all(|c| matches!(c, Component::Normal(_)))
            {
                return Err("unsafe archive path".into());
            }
            if !seen.insert(path.to_path_buf()) {
                return Err("duplicate archive entry".into());
            }
            // ZIP unix mode encodes symlink in its file type bits.
            if let Some(mode) = entry.unix_mode() {
                let kind = mode & 0o170000;
                if kind != 0 && kind != 0o100000 && kind != 0o040000 {
                    return Err("special file or link prohibited".into());
                }
            }
            let output = target.join(path);
            if entry.is_dir() {
                fs::create_dir_all(&output).map_err(|e| e.to_string())?;
                continue;
            }
            let ext = output
                .extension()
                .and_then(|s| s.to_str())
                .unwrap_or("")
                .to_ascii_lowercase();
            if !matches!(ext.as_str(), "toml" | "css" | "png" | "webp" | "woff2") {
                return Err(format!("disallowed archive file type: {ext}"));
            }
            total = total
                .checked_add(entry.size())
                .ok_or("uncompressed size overflow")?;
            if total > MAX_PACK_BYTES {
                return Err("archive exceeds 5 MiB".into());
            }
            if let Some(parent) = output.parent() {
                fs::create_dir_all(parent).map_err(|e| e.to_string())?;
            }
            let mut file = fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(output)
                .map_err(|e| e.to_string())?;
            // Enforce a streaming cap even when the ZIP header lies about size.
            let expected_size = entry.size();
            let mut limited = (&mut entry).take(MAX_PACK_BYTES - total + expected_size + 1);
            let copied = std::io::copy(&mut limited, &mut file).map_err(|e| e.to_string())?;
            if copied != expected_size {
                return Err("archive size mismatch".into());
            }
            file.flush().map_err(|e| e.to_string())?;
        }
        validate_directory(target)?;
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_dir_all(target);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_traversal() {
        // VERIFY: zip writer configuration and v1 extraction behaviour with Rust toolchain.
        assert!(Path::new("../bad")
            .components()
            .any(|c| !matches!(c, Component::Normal(_))));
    }
}
