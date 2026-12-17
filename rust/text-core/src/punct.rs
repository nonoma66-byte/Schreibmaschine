use serde::Serialize;

#[cfg(feature = "onnx")]
use crate::onnx_runtime::LoadedOnnxModel;
#[cfg(feature = "onnx")]
use ort::value::Tensor;

/// Wort-Vorhersage für T1 (Zeichensetzung) mit exakten Unicode-Zeichen-Offsets im Eingabetext.
#[derive(Debug, Clone, Serialize)]
pub struct PunctWordPrediction {
    pub word: String,
    pub start: usize,
    pub end: usize,
    pub existing: String,
    pub label: String,
    pub prob: f64,
}

#[derive(Debug, Clone)]
struct WordOccurrence {
    word: String,
    start_char: usize,
    end_char: usize,
    existing_punct: String,
    paragraph_id: usize,
}

fn is_word_char(ch: char) -> bool {
    ch.is_alphanumeric() || ch == '-' || ch == '\'' || ch == '’'
}

fn is_punct_char(ch: char) -> bool {
    matches!(ch, ',' | '.' | '?' | '!' | ':' | ';' | '—' | '–')
}

/// Zerlegt (ggf. `\0`-maskierten) Text in Wörter mit exakten Unicode-Char-Offsets und folgt danach stehender Zeichensetzung.
fn extract_word_occurrences(text: &str) -> Vec<WordOccurrence> {
    let chars: Vec<char> = text.chars().collect();
    let n = chars.len();
    let mut out = Vec::new();
    let mut i = 0;
    let mut para_id = 0usize;

    while i < n {
        let ch = chars[i];
        if ch == '\0' {
            para_id += 1;
            while i < n && chars[i] == '\0' {
                i += 1;
            }
            continue;
        }
        if ch == '\n' {
            // Leerzeile oder Zeilenumbruch trennt Absätze (keine satzübergreifenden Kommas über Absätze)
            if i + 1 < n && chars[i + 1] == '\n' {
                para_id += 1;
            }
            i += 1;
            continue;
        }
        if is_word_char(ch) {
            let start = i;
            while i < n && is_word_char(chars[i]) {
                i += 1;
            }
            let end = i;
            let raw: String = chars[start..end].iter().collect();
            let trimmed = raw.trim_matches(|c| c == '-' || c == '\'' || c == '’');
            if trimmed.is_empty() {
                continue;
            }
            // Exakte Trim-Offsets berechnen
            let lead_trim = raw.chars().take_while(|&c| c == '-' || c == '\'' || c == '’').count();
            let trail_trim = raw
                .chars()
                .rev()
                .take_while(|&c| c == '-' || c == '\'' || c == '’')
                .count();
            let w_start = start + lead_trim;
            let w_end = end.saturating_sub(trail_trim);
            if w_end <= w_start {
                continue;
            }
            // Directly following punctuation (before next whitespace/word)
            let mut existing = String::new();
            let mut j = w_end;
            while j < n && is_punct_char(chars[j]) {
                existing.push(chars[j]);
                j += 1;
            }
            out.push(WordOccurrence {
                word: chars[w_start..w_end].iter().collect(),
                start_char: w_start,
                end_char: w_end,
                existing_punct: existing,
                paragraph_id: para_id,
            });
            continue;
        }
        i += 1;
    }
    out
}

#[cfg(feature = "onnx")]
fn softmax_max(logits: &[f32]) -> (usize, f64) {
    if logits.is_empty() {
        return (0, 0.0);
    }
    let max_val = logits.iter().copied().fold(f32::NEG_INFINITY, f32::max);
    let mut sum = 0.0f64;
    let mut best_idx = 0usize;
    let mut best_exp = 0.0f64;
    for (idx, &v) in logits.iter().enumerate() {
        let e = ((v - max_val) as f64).exp();
        sum += e;
        if e > best_exp {
            best_exp = e;
            best_idx = idx;
        }
    }
    if sum <= 0.0 {
        (0, 0.0)
    } else {
        (best_idx, best_exp / sum)
    }
}

#[cfg(feature = "onnx")]
fn run_punct_chunk(
    model: &mut LoadedOnnxModel,
    chunk_words: &[WordOccurrence],
) -> Result<Vec<(String, f64)>, String> {
    if chunk_words.is_empty() {
        return Ok(Vec::new());
    }

    // Reinen Wortstrom mit Leerzeichen zusammensetzen und Byte-Spannen merken
    let mut joined = String::new();
    let mut word_byte_spans: Vec<(usize, usize)> = Vec::with_capacity(chunk_words.len());
    for (idx, w) in chunk_words.iter().enumerate() {
        if idx > 0 {
            joined.push(' ');
        }
        let b_start = joined.len();
        joined.push_str(&w.word);
        let b_end = joined.len();
        word_byte_spans.push((b_start, b_end));
    }

    let encoding = model
        .tokenizer
        .encode(joined.as_str(), true)
        .map_err(|e| format!("Tokenizer-Fehler (T1): {e}"))?;

    let ids: Vec<i64> = encoding.get_ids().iter().map(|&id| id as i64).collect();
    let mask: Vec<i64> = encoding
        .get_attention_mask()
        .iter()
        .map(|&m| m as i64)
        .collect();
    let offsets = encoding.get_offsets();
    let special = encoding.get_special_tokens_mask();

    let seq_len = ids.len();
    if seq_len == 0 {
        return Ok(vec![("0".to_string(), 0.0); chunk_words.len()]);
    }

    let input_ids_tensor = Tensor::from_array(([1usize, seq_len], ids))
        .map_err(|e| format!("Tensor-Fehler input_ids (T1): {e}"))?;
    let mask_tensor = Tensor::from_array(([1usize, seq_len], mask))
        .map_err(|e| format!("Tensor-Fehler attention_mask (T1): {e}"))?;

    let outputs = model
        .session
        .run(ort::inputs![
            "input_ids" => input_ids_tensor,
            "attention_mask" => mask_tensor
        ])
        .map_err(|e| format!("ONNX Inferenz-Fehler (T1): {e}"))?;

    let (shape, data) = outputs[0]
        .try_extract_tensor::<f32>()
        .map_err(|e| format!("ONNX Output-Extraktion fehlgeschlagen (T1): {e}"))?;

    if shape.len() != 3 || (shape[1] as usize) < seq_len {
        return Err(format!("Unerwartete Output-Form (T1): {:?}", shape));
    }
    let num_labels = shape[2] as usize;

    // Zu jedem Wort den *letzten* zugehörigen Subword-Token ermitteln (Standard für fullstop-punctuation)
    let mut last_tok_for_word: Vec<Option<usize>> = vec![None; chunk_words.len()];
    let mut w_cursor = 0usize;
    for tok_idx in 0..seq_len {
        if special.get(tok_idx).copied().unwrap_or(0) != 0 {
            continue;
        }
        let (ts, te) = offsets[tok_idx];
        if te <= ts {
            continue;
        }
        while w_cursor < word_byte_spans.len() && word_byte_spans[w_cursor].1 <= ts {
            w_cursor += 1;
        }
        if w_cursor < word_byte_spans.len() {
            let (ws, we) = word_byte_spans[w_cursor];
            if ts < we && te > ws {
                last_tok_for_word[w_cursor] = Some(tok_idx);
            }
        }
    }

    let mut preds = Vec::with_capacity(chunk_words.len());
    for tok_opt in last_tok_for_word {
        if let Some(tok_idx) = tok_opt {
            let base = tok_idx * num_labels;
            let slice = &data[base..base + num_labels];
            let (best_id, prob) = softmax_max(slice);
            let label = model
                .id2label
                .get(&best_id)
                .cloned()
                .unwrap_or_else(|| match best_id {
                    1 => ".".to_string(),
                    2 => ",".to_string(),
                    3 => "?".to_string(),
                    4 => "-".to_string(),
                    5 => ":".to_string(),
                    _ => "0".to_string(),
                });
            preds.push((label, (prob * 1000.0).round() / 1000.0));
        } else {
            preds.push(("0".to_string(), 0.0));
        }
    }

    Ok(preds)
}

#[cfg(feature = "onnx")]
pub fn predict_punctuation(
    model: &mut LoadedOnnxModel,
    masked_text: &str,
) -> Result<Vec<PunctWordPrediction>, String> {
    let words = extract_word_occurrences(masked_text);
    if words.is_empty() {
        return Ok(Vec::new());
    }

    // Nach Absätzen gruppieren, dann in sichere 160-Wort-Chunks (mit 24-Wort-Overlap) schneiden
    const MAX_CHUNK_WORDS: usize = 160;
    const OVERLAP_WORDS: usize = 24;

    let mut all_preds: Vec<PunctWordPrediction> = Vec::with_capacity(words.len());
    let mut p_start = 0usize;
    while p_start < words.len() {
        let pid = words[p_start].paragraph_id;
        let mut p_end = p_start + 1;
        while p_end < words.len() && words[p_end].paragraph_id == pid {
            p_end += 1;
        }
        let para_slice = &words[p_start..p_end];

        if para_slice.len() <= MAX_CHUNK_WORDS {
            let chunk_preds = run_punct_chunk(model, para_slice)?;
            for (w, (label, prob)) in para_slice.iter().zip(chunk_preds) {
                all_preds.push(PunctWordPrediction {
                    word: w.word.clone(),
                    start: w.start_char,
                    end: w.end_char,
                    existing: w.existing_punct.clone(),
                    label,
                    prob,
                });
            }
        } else {
            let step = MAX_CHUNK_WORDS - OVERLAP_WORDS;
            let mut offset = 0usize;
            let mut emitted_up_to = 0usize;
            while offset < para_slice.len() {
                let end = (offset + MAX_CHUNK_WORDS).min(para_slice.len());
                let chunk = &para_slice[offset..end];
                let chunk_preds = run_punct_chunk(model, chunk)?;

                // Überlappungs-Rand glatt aufteilen: erste Hälfte aus Vorgänger, zweite aus Nachfolger
                let keep_from = if offset == 0 {
                    0
                } else {
                    emitted_up_to.saturating_sub(offset)
                };
                let keep_until = if end == para_slice.len() {
                    chunk.len()
                } else {
                    chunk.len().saturating_sub(OVERLAP_WORDS / 2)
                };

                for idx in keep_from..keep_until {
                    let w = &chunk[idx];
                    let (ref label, prob) = chunk_preds[idx];
                    all_preds.push(PunctWordPrediction {
                        word: w.word.clone(),
                        start: w.start_char,
                        end: w.end_char,
                        existing: w.existing_punct.clone(),
                        label: label.clone(),
                        prob,
                    });
                }
                emitted_up_to = offset + keep_until;
                if end == para_slice.len() {
                    break;
                }
                offset += step;
            }
        }

        p_start = p_end;
    }

    Ok(all_preds)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_words_with_exact_unicode_offsets_and_skips_masked_areas() {
        let text = "Über die Brücke\0\0\0ging er, weil es regnete.";
        let words = extract_word_occurrences(text);
        let chars: Vec<char> = text.chars().collect();
        let extracted: Vec<String> = words
            .iter()
            .map(|w| chars[w.start_char..w.end_char].iter().collect())
            .collect();
        assert_eq!(
            extracted,
            vec!["Über", "die", "Brücke", "ging", "er", "weil", "es", "regnete"]
        );
        assert_eq!(words[4].existing_punct, ",");
        assert_eq!(words[7].existing_punct, ".");
        assert_ne!(words[2].paragraph_id, words[3].paragraph_id);
    }
}
