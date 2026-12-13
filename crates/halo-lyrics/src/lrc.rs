//! Minimal line-timed LRC parser. No word timings or translation synthesis.
use halo_proto::{Granularity, LyricLine, LyricRole, LyricsDoc};

#[derive(Debug, PartialEq, Eq)]
pub enum LrcError {
    NoTimedLines,
    TooLarge,
}

fn timestamp_ms(token: &str) -> Option<u64> {
    let (minutes, rest) = token.split_once(':')?;
    let minutes: u64 = minutes.parse().ok()?;
    let (seconds, fraction) = rest.split_once('.').unwrap_or((rest, ""));
    let seconds: u64 = seconds.parse().ok()?;
    if seconds >= 60 || fraction.len() > 3 || !fraction.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let fraction_ms: u64 = match fraction.len() {
        0 => 0,
        1 => fraction.parse::<u64>().ok()? * 100,
        2 => fraction.parse::<u64>().ok()? * 10,
        _ => fraction.parse().ok()?,
    };
    minutes
        .checked_mul(60_000)?
        .checked_add(seconds * 1_000)?
        .checked_add(fraction_ms)
}

pub fn parse_lrc(source: &str, input: &str) -> Result<LyricsDoc, LrcError> {
    let mut timed = Vec::<(u64, String)>::new();
    let mut budget = 4_000_000usize;
    for line in input.lines() {
        let mut rest = line.trim();
        let mut times = Vec::new();
        while let Some(after_open) = rest.strip_prefix('[') {
            let Some((token, remainder)) = after_open.split_once(']') else {
                break;
            };
            let Some(ms) = timestamp_ms(token) else {
                break;
            };
            times.push(ms);
            rest = remainder;
        }
        for time in times {
            if rest.len() > 8192 {
                return Err(LrcError::TooLarge);
            }
            budget = budget
                .checked_sub(rest.len() + 160)
                .ok_or(LrcError::TooLarge)?;
            timed.push((time, rest.trim().to_string()));
        }
    }
    if timed.is_empty() {
        return Err(LrcError::NoTimedLines);
    }
    timed.sort_by_key(|(t, _)| *t);
    let mut lines: Vec<_> = (0..timed.len())
        .map(|i| {
            let (start, text) = &timed[i];
            // Final-line end is not present in LRC; leave end == start until track duration is known.
            let end = timed.get(i + 1).map(|(t, _)| *t).unwrap_or(*start);
            LyricLine {
                start_ms: *start,
                end_ms: end,
                text: text.clone(),
                role: LyricRole::Main,
                voice: 1,
                words: vec![],
                translation: None,
                romanization: None,
            }
        })
        .collect();
    let mut granularity = Granularity::Line;
    for line in &mut lines {
        if let Some(words) = enhanced(&line.text, line.start_ms, line.end_ms) {
            line.text = words.iter().map(|w| w.text.as_str()).collect();
            line.words = words;
            granularity = Granularity::Word;
        }
    }
    Ok(LyricsDoc {
        source: source.into(),
        granularity,
        language: None,
        lines,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn golden_file() {
        let doc = parse_lrc("fixture", include_str!("../tests/fixtures/basic.lrc")).unwrap();
        let expected = include_str!("../tests/fixtures/basic.expected");
        let rendered = doc
            .lines
            .iter()
            .map(|l| format!("{}|{}|{}", l.start_ms, l.end_ms, l.text))
            .collect::<Vec<_>>()
            .join("\n");
        assert_eq!(rendered.trim(), expected.trim());
    }
    #[test]
    fn repeated_tags_and_metadata() {
        let doc = parse_lrc("fixture", "[ar:Someone]\n[00:01.2][00:02.34]hi").unwrap();
        assert_eq!(
            doc.lines.iter().map(|l| l.start_ms).collect::<Vec<_>>(),
            vec![1200, 2340]
        );
    }
    #[test]
    fn rejects_untimed() {
        assert_eq!(parse_lrc("x", "[ar:artist]"), Err(LrcError::NoTimedLines));
    }
    #[test]
    fn does_not_invent_end_time() {
        assert_eq!(
            parse_lrc("x", "[00:01.00]last").unwrap().lines[0].end_ms,
            1000
        );
    }
}

fn enhanced(text: &str, start: u64, end: u64) -> Option<Vec<halo_proto::LyricWord>> {
    let mut words = Vec::new();
    let mut at = start;
    let mut parts = text.split('<');
    let mut fragment = parts.next()?;
    for token in parts {
        let (stamp, next) = token.split_once('>')?;
        let time = timestamp_ms(stamp)?;
        if time < at || (end > start && time > end) {
            return None;
        }
        if !fragment.is_empty() {
            words.push(halo_proto::LyricWord {
                start_ms: at,
                end_ms: time,
                text: fragment.into(),
            });
        }
        at = time;
        fragment = next;
    }
    if at == start && words.is_empty() {
        return None;
    }
    if !fragment.is_empty() {
        words.push(halo_proto::LyricWord {
            start_ms: at,
            end_ms: end.max(at),
            text: fragment.into(),
        });
    }
    (!words.is_empty()).then_some(words)
}
#[test]
fn enhanced_lrc() {
    let doc = parse_lrc("user", "[00:01]<00:01>Sing <00:02>along<00:03>").unwrap();
    assert_eq!(doc.lines[0].text, "Sing along");
    assert_eq!(doc.lines[0].words[1].start_ms, 2000);
}
