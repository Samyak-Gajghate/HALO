//! Absolute media-time TTML, including AMLL and Apple-style timed spans.
use crate::{Granularity, LyricLine, LyricRole, LyricWord, LyricsDoc};
use roxmltree::{Document, Node, ParsingOptions};

fn time(s: &str) -> Option<u64> {
    let value = if let Some(ms) = s.strip_suffix("ms") {
        ms.parse::<f64>().ok()?
    } else {
        let mut fields = s.trim_end_matches('s').rsplit(':');
        let sec = fields.next()?.parse::<f64>().ok()?;
        let min = fields.next().unwrap_or("0").parse::<u64>().ok()?;
        let hour = fields.next().unwrap_or("0").parse::<u64>().ok()?;
        if fields.next().is_some() || sec < 0.0 {
            return None;
        }
        ((hour as f64 * 60.0 + min as f64) * 60.0 + sec) * 1000.0
    };
    (0.0..=604800000.0)
        .contains(&value)
        .then(|| value.round() as u64)
}
fn attr<'a>(n: Node<'a, '_>, name: &str) -> Option<&'a str> {
    n.attributes().find(|a| a.name() == name).map(|a| a.value())
}
fn plain(n: Node) -> String {
    n.descendants()
        .filter(Node::is_text)
        .filter_map(|c| c.text())
        .collect()
}
fn end(n: Node, start: u64) -> Option<u64> {
    attr(n, "end")
        .and_then(time)
        .or_else(|| attr(n, "dur").and_then(time).map(|v| start + v))
        .filter(|&e| e > start)
}
pub fn parse_ttml(source: &str, input: &str) -> Result<LyricsDoc, &'static str> {
    if input.len() > 524288 {
        return Err("TTML exceeds 512 KiB");
    }
    let doc = Document::parse_with_options(
        input,
        ParsingOptions {
            allow_dtd: false,
            nodes_limit: 50000,
            ..Default::default()
        },
    )
    .map_err(|_| "Invalid TTML XML")?;
    let root = doc.root_element();
    if root.tag_name().name() != "tt" {
        return Err("Expected TTML root");
    }
    let mut lines = Vec::new();
    for p in root
        .descendants()
        .filter(|n| n.is_element() && n.tag_name().name() == "p")
    {
        let mut words: Vec<LyricWord> = Vec::new();
        let mut prefix = String::new();
        let mut translation = None;
        let mut romanization = None;
        for n in p.children().filter(|n| n.is_text() || n.is_element()) {
            let value = plain(n);
            match attr(n, "role") {
                Some("x-translation") => {
                    translation = Some(value.trim().to_owned());
                    continue;
                }
                Some("x-roman" | "x-romanization") => {
                    romanization = Some(value.trim().to_owned());
                    continue;
                }
                Some("x-bg" | "x-background") => continue,
                _ => {}
            }
            if value.is_empty() {
                continue;
            }
            if let Some(start) = attr(n, "begin").and_then(time) {
                if words.len() >= 512 || words.last().is_some_and(|w| w.start_ms > start) {
                    return Err("Invalid word order or length");
                }
                words.push(LyricWord {
                    start_ms: start,
                    end_ms: end(n, start).unwrap_or(0),
                    text: std::mem::take(&mut prefix) + &value,
                });
            } else if !value.contains('\n') || !value.trim().is_empty() {
                if let Some(w) = words.last_mut() {
                    w.text.push_str(&value);
                } else {
                    prefix.push_str(&value);
                }
            }
        }
        let Some(start) = attr(p, "begin")
            .and_then(time)
            .or_else(|| words.first().map(|w| w.start_ms))
        else {
            continue;
        };
        let stop = end(p, start)
            .or_else(|| words.last().map(|w| w.end_ms).filter(|&e| e > start))
            .unwrap_or(0);
        let text = if words.is_empty() {
            prefix
        } else {
            words.iter().map(|w| w.text.as_str()).collect()
        };
        if text.trim().is_empty() {
            continue;
        }
        let voice = attr(p, "agent")
            .and_then(|s| s.trim_start_matches('v').parse().ok())
            .unwrap_or(0);
        lines.push(LyricLine {
            start_ms: start,
            end_ms: stop,
            text: text.trim().to_owned(),
            role: LyricRole::Main,
            voice,
            words,
            translation,
            romanization,
        });
    }
    if lines.is_empty() {
        return Err("No timed TTML lines");
    }
    lines.sort_by_key(|l| l.start_ms);
    for i in 0..lines.len() {
        let next = lines.get(i + 1).map(|l| l.start_ms);
        let line = &mut lines[i];
        if line.end_ms == 0 {
            line.end_ms = next
                .filter(|&s| s > line.start_ms)
                .unwrap_or(line.start_ms + 4000);
        }
        let mut stop = line.end_ms;
        for w in line.words.iter_mut().rev() {
            if w.end_ms == 0 {
                w.end_ms = stop.max(w.start_ms + 1);
            }
            stop = w.start_ms;
        }
    }
    let granularity = if lines.iter().any(|l| !l.words.is_empty()) {
        Granularity::Word
    } else {
        Granularity::Line
    };
    Ok(LyricsDoc {
        source: source.into(),
        granularity,
        language: attr(root, "lang").map(str::to_owned),
        lines,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn syllables_and_annotations() {
        let d = parse_ttml("test", include_str!("../tests/fixtures/voices.ttml")).unwrap();
        assert_eq!(d.granularity, Granularity::Word);
        let l = &d.lines[0];
        assert_eq!((l.start_ms, l.end_ms, l.voice), (1000, 3900, 1));
        assert_eq!(l.text, "Light & air");
        assert_eq!(l.words[1].start_ms, 2000);
        assert_eq!(l.translation.as_deref(), Some("Lumière et air"));
        assert_eq!(l.romanization.as_deref(), Some("lait and air"));
        assert_eq!(d.lines[1].voice, 2);
        assert_eq!(d.lines[1].end_ms, 6500);
    }
    #[test]
    fn invalid_xml_and_clock() {
        for bad in [
            "<!DOCTYPE tt [<!ENTITY x 'test'>]><tt><p begin='1s'>&x;</p></tt>",
            "<tt><p begin='NaN'>x</p></tt>",
            "<tt><p>hi</p></tt>",
        ] {
            assert!(parse_ttml("test", bad).is_err());
        }
        assert_eq!(time("1:02:03.456"), Some(3723456));
    }
}
