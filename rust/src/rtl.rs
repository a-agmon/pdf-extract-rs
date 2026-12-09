//! Conservative restoration of horizontal Hebrew runs stored in visual order.
//!
//! This does not infer paragraph, column or table reading order. Geometry is
//! required before reversing a run, so already-logical right-to-left text stays
//! unchanged. The published raw extraction mode remains available.

use std::collections::BTreeSet;

#[derive(Clone, Copy)]
pub(crate) struct Glyph {
    pub start: usize,
    pub end: usize,
    pub x: f64,
    pub y: f64,
    pub size: f64,
    pub horizontal: bool,
    pub word_start: bool,
}

fn hebrew(c: char) -> bool {
    matches!(c, '\u{05d0}'..='\u{05ea}' | '\u{05ef}'..='\u{05f2}' | '\u{fb1d}'..='\u{fb4f}')
        && !mark(c)
}

fn mark(c: char) -> bool {
    matches!(c, '\u{0591}'..='\u{05bd}' | '\u{05bf}' | '\u{05c1}'..='\u{05c2}' |
        '\u{05c4}'..='\u{05c5}' | '\u{05c7}' | '\u{fb1e}')
}

fn boundary(s: &str) -> bool {
    s.chars().any(|c| {
        matches!(c, '\n' | '\r' | '\u{061c}' | '\u{200e}' | '\u{200f}' |
            '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
            || (c.is_alphanumeric() && !hebrew(c) && !mark(c))
    })
}

fn mirror(c: char) -> char {
    match c {
        '(' => ')',
        ')' => '(',
        '[' => ']',
        ']' => '[',
        '{' => '}',
        '}' => '{',
        '<' => '>',
        '>' => '<',
        _ => c,
    }
}

fn restore_run(text: &str, glyphs: &[Glyph], output: &mut String) {
    let mut previous = None;
    let (mut forward, mut backward) = (0, 0);
    let mut ambiguous_mapping = false;
    for glyph in glyphs {
        let mapped = &text[glyph.start..glyph.end];
        ambiguous_mapping |=
            mapped.chars().nth(1).is_some() && mapped.chars().any(|c| mirror(c) != c);
        if mapped.chars().any(hebrew) {
            if let Some(x) = previous {
                let dx: f64 = glyph.x - x;
                if dx > glyph.size * 0.02 {
                    forward += 1;
                }
                if dx < -glyph.size * 0.02 {
                    backward += 1;
                }
            }
            previous = Some(glyph.x);
        }
    }
    let Some(first) = glyphs.first() else { return };
    let last = glyphs.last().expect("nonempty glyph run");
    let raw = &text[first.start..last.end];
    if ambiguous_mapping || forward == 0 || backward != 0 {
        output.push_str(raw);
        return;
    }
    // Preserve edge whitespace. Keep marks attached to their base character,
    // including a multi-codepoint ToUnicode mapping, instead of reversing UTF-8
    // bytes or moving Hebrew vowel points onto another letter.
    let characters: Vec<_> = raw.char_indices().collect();
    let mut start = characters
        .iter()
        .position(|(_, c)| hebrew(*c))
        .expect("Hebrew run");
    let mut end = characters
        .iter()
        .rposition(|(_, c)| hebrew(*c))
        .expect("Hebrew run")
        + 1;
    while end < characters.len() && mark(characters[end].1) {
        end += 1;
    }
    // Neutrals next to another script belong to that surrounding text. Include
    // balanced brackets around Hebrew, while preserving e.g. the colon in
    // "MRI: [Hebrew]" at its original boundary.
    let mut brackets = Vec::new();
    let mut paired = BTreeSet::new();
    for (index, (_, c)) in characters.iter().enumerate() {
        if matches!(c, '(' | '[' | '{' | '<') {
            brackets.push((index, *c));
        } else if matches!(c, ')' | ']' | '}' | '>') {
            if let Some(&(open, opening)) = brackets.last() {
                if mirror(opening) == *c {
                    brackets.pop();
                    if open < end && index >= start {
                        start = start.min(open);
                        end = end.max(index + 1);
                        paired.insert(characters[open].0);
                        paired.insert(characters[index].0);
                    }
                }
            }
        }
    }
    let start_byte = characters[start].0;
    let end_byte = characters.get(end).map_or(raw.len(), |(offset, _)| *offset);
    output.push_str(&raw[..start_byte]);
    let mut clusters: Vec<(String, bool)> = Vec::new();
    let body_start = first.start + start_byte;
    let body_end = first.start + end_byte;
    let mut copied = body_start;
    for glyph in glyphs {
        let start = glyph.start.max(body_start);
        let end = glyph.end.min(body_end);
        if start >= end {
            continue;
        }
        for c in text[copied..start].chars() {
            clusters.push((c.to_string(), false));
        }
        let mapped = &text[start..end];
        if mapped.chars().all(mark) && !clusters.is_empty() {
            clusters
                .last_mut()
                .expect("existing base")
                .0
                .push_str(mapped);
        } else {
            // A glyph may map to several Unicode characters (a ligature).
            // Its internal mapping is an atomic unit, not visual glyph order.
            clusters.push((mapped.to_owned(), paired.contains(&(start - first.start))));
        }
        copied = end;
    }
    for c in text[copied..body_end].chars() {
        clusters.push((c.to_string(), false));
    }
    for (cluster, mirrored) in clusters.iter().rev() {
        let mut characters = cluster.chars();
        let first = characters.next().expect("nonempty cluster");
        if *mirrored {
            output.push(mirror(first));
            output.extend(characters);
        } else {
            output.push_str(cluster);
        }
    }
    output.push_str(&raw[end_byte..]);
}

pub(crate) fn normalize(text: &str, glyphs: &[Glyph]) -> String {
    let mut output = String::with_capacity(text.len());
    let mut run = Vec::new();
    let mut copied = 0;
    for glyph in glyphs {
        let raw = &text[glyph.start..glyph.end];
        let separate = run.last().is_some_and(|previous: &Glyph| {
            let gap = &text[previous.end..glyph.start];
            let size = glyph.size.max(previous.size);
            boundary(gap)
                || (glyph.y - previous.y).abs() > size * 0.5
                || (glyph.x - previous.x).abs() > size * 3.0
                || (glyph.word_start && glyph.x < previous.x - size * 0.02)
        });
        if !glyph.horizontal || boundary(raw) || separate {
            if let Some(first) = run.first() {
                output.push_str(&text[copied..first.start]);
                restore_run(text, &run, &mut output);
                copied = run.last().expect("nonempty run").end;
                run.clear();
            }
        }
        if glyph.horizontal && !boundary(raw) {
            run.push(*glyph);
        }
    }
    if let Some(first) = run.first() {
        output.push_str(&text[copied..first.start]);
        restore_run(text, &run, &mut output);
        copied = run.last().expect("nonempty run").end;
    }
    output.push_str(&text[copied..]);
    output
}

#[cfg(test)]
mod tests {
    use super::*;

    fn glyphs(text: &str, advance: f64) -> Vec<Glyph> {
        let mut x = 300.0;
        text.char_indices()
            .map(|(start, c)| {
                let glyph = Glyph {
                    start,
                    end: start + c.len_utf8(),
                    x,
                    y: 20.0,
                    size: 12.0,
                    horizontal: true,
                    word_start: false,
                };
                if !mark(c) {
                    x += advance;
                }
                glyph
            })
            .collect()
    }

    #[test]
    fn restores_visual_hebrew_words_and_spaces() {
        let raw = " םלוע םולש ";
        assert_eq!(normalize(raw, &glyphs(raw, 6.0)), " שלום עולם ");
    }

    #[test]
    fn preserves_logical_hebrew_and_all_ltr_text() {
        let logical = "שלום עולם";
        assert_eq!(normalize(logical, &glyphs(logical, -6.0)), logical);
        let ltr = "MRI: 123.45 mg/ml (09/12/2026)";
        assert_eq!(normalize(ltr, &glyphs(ltr, 6.0)), ltr);
    }

    #[test]
    fn preserves_numbers_and_ltr_boundary_punctuation() {
        let raw = "MRI: םולש 123.45 mg/ml (09/12/2026)";
        assert_eq!(
            normalize(raw, &glyphs(raw, 6.0)),
            "MRI: שלום 123.45 mg/ml (09/12/2026)"
        );
    }

    #[test]
    fn restores_balanced_brackets_and_internal_punctuation() {
        for (raw, expected) in [
            ("(םולש)", "(שלום)"),
            ("(םלוע) םולש", "שלום (עולם)"),
            ("ןטק ,םולש", "שלום, קטן"),
        ] {
            assert_eq!(normalize(raw, &glyphs(raw, 6.0)), expected);
        }
    }

    #[test]
    fn keeps_vowel_points_attached_to_their_base() {
        let raw = "םוֹלשָׁ";
        assert_eq!(normalize(raw, &glyphs(raw, 6.0)), "שָׁלוֹם");
    }

    #[test]
    fn avoids_ambiguous_rotated_or_single_glyph_runs() {
        let raw = "םולש";
        let mut rotated = glyphs(raw, 6.0);
        for glyph in &mut rotated {
            glyph.horizontal = false;
        }
        assert_eq!(normalize(raw, &rotated), raw);
        assert_eq!(normalize("א", &glyphs("א", 6.0)), "א");
    }

    #[test]
    fn preserves_multicharacter_unicode_mappings_as_atomic_units() {
        let raw = "גדאב";
        let glyphs = vec![
            Glyph {
                start: 0,
                end: 4,
                x: 20.0,
                y: 20.0,
                size: 12.0,
                horizontal: true,
                word_start: false,
            },
            Glyph {
                start: 4,
                end: 8,
                x: 26.0,
                y: 20.0,
                size: 12.0,
                horizontal: true,
                word_start: false,
            },
        ];
        assert_eq!(normalize(raw, &glyphs), "אבגד");
    }

    #[test]
    fn leaves_equal_positions_unchanged_and_preserves_unpaired_brackets() {
        let raw = "םולש";
        assert_eq!(normalize(raw, &glyphs(raw, 0.0)), raw);
        let raw = "םו)לש";
        let result = normalize(raw, &glyphs(raw, 6.0));
        let mut before: Vec<_> = raw.chars().collect();
        let mut after: Vec<_> = result.chars().collect();
        before.sort_unstable();
        after.sort_unstable();
        assert_eq!(before, after);
    }

    #[test]
    fn preserves_ambiguous_brackets_inside_a_multicharacter_mapping() {
        let raw = "(גד)אב";
        let glyphs = vec![
            Glyph {
                start: 0,
                end: 1,
                x: 20.0,
                y: 20.0,
                size: 12.0,
                horizontal: true,
                word_start: false,
            },
            Glyph {
                start: 1,
                end: 6,
                x: 26.0,
                y: 20.0,
                size: 12.0,
                horizontal: true,
                word_start: false,
            },
            Glyph {
                start: 6,
                end: 10,
                x: 32.0,
                y: 20.0,
                size: 12.0,
                horizontal: true,
                word_start: false,
            },
        ];
        assert_eq!(normalize(raw, &glyphs), raw);
    }
}
