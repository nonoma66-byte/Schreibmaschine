use serde::Serialize;

#[cfg(feature = "onnx")]
use crate::onnx_runtime::LoadedOnnxModel;
#[cfg(feature = "onnx")]
use ort::value::Tensor;

/// Erkannte Zero-Shot-Entität (T2 GLiNER) mit exakten Unicode-Zeichen-Offsets.
#[derive(Debug, Clone, Serialize)]
pub struct NerEntity {
    pub start: usize,
    pub end: usize,
    pub text: String,
    pub label: String,
    pub score: f64,
}

#[derive(Debug, Clone)]
struct WordSpan {
    word: String,
    start_char: usize,
    end_char: usize,
}

/// Zerlegt (ggf. `\0`-maskierten) Text in whitespace-/interpunktionsgetrennte Wörter (GLiNER-kompatibel)
/// mit exakten Unicode-Zeichen-Offsets.
fn split_words_with_offsets(text: &str) -> Vec<Vec<WordSpan>> {
    let chars: Vec<char> = text.chars().collect();
    let n = chars.len();
    let mut paragraphs: Vec<Vec<WordSpan>> = Vec::new();
    let mut current: Vec<WordSpan> = Vec::new();
    let mut i = 0usize;

    while i < n {
        let ch = chars[i];
        if ch == '\0' {
            if !current.is_empty() {
                paragraphs.push(std::mem::take(&mut current));
            }
            while i < n && chars[i] == '\0' {
                i += 1;
            }
            continue;
        }
        if ch == '\n' {
            if i + 1 < n && chars[i + 1] == '\n' && !current.is_empty() {
                paragraphs.push(std::mem::take(&mut current));
            }
            i += 1;
            continue;
        }
        if ch.is_whitespace() {
            i += 1;
            continue;
        }
        // Wort (inkl. Bindestrich/Apostroph im Inneren) oder einzelnes Satzzeichen-Token
        if ch.is_alphanumeric() {
            let start = i;
            while i < n
                && (chars[i].is_alphanumeric()
                    || ((chars[i] == '-' || chars[i] == '\'' || chars[i] == '’')
                        && i + 1 < n
                        && chars[i + 1].is_alphanumeric()))
            {
                i += 1;
            }
            current.push(WordSpan {
                word: chars[start..i].iter().collect(),
                start_char: start,
                end_char: i,
            });
        } else {
            let start = i;
            i += 1;
            current.push(WordSpan {
                word: chars[start..i].iter().collect(),
                start_char: start,
                end_char: i,
            });
        }
    }
    if !current.is_empty() {
        paragraphs.push(current);
    }
    paragraphs
}

#[cfg(feature = "onnx")]
fn sigmoid(x: f32) -> f64 {
    1.0 / (1.0 + (-(x as f64)).exp())
}

#[cfg(feature = "onnx")]
fn run_gliner_chunk(
    model: &mut LoadedOnnxModel,
    words: &[WordSpan],
    labels: &[String],
    threshold: f64,
    orig_chars: &[char],
) -> Result<Vec<NerEntity>, String> {
    if words.is_empty() || labels.is_empty() {
        return Ok(Vec::new());
    }

    let max_width = model.gliner_max_width.clamp(1, 16);
    let cls_id = model
        .tokenizer
        .token_to_id("[CLS]")
        .or_else(|| model.tokenizer.token_to_id("<s>"))
        .unwrap_or(1) as i64;
    let sep_id = model
        .tokenizer
        .token_to_id("[SEP]")
        .or_else(|| model.tokenizer.token_to_id("</s>"))
        .unwrap_or(2) as i64;
    let ent_id = model
        .tokenizer
        .token_to_id("<<ENT>>")
        .unwrap_or(250103) as i64;
    let gliner_sep_id = model
        .tokenizer
        .token_to_id("<<SEP>>")
        .unwrap_or(250104) as i64;

    // 1. Prompt aufbauen: [CLS] <<ENT>> label_0 <<ENT>> label_1 ... <<SEP>
    let mut input_ids: Vec<i64> = Vec::with_capacity(words.len() * 2 + labels.len() * 4 + 8);
    let mut words_mask: Vec<i64> = Vec::with_capacity(words.len() * 2 + labels.len() * 4 + 8);

    input_ids.push(cls_id);
    words_mask.push(0);

    for label in labels {
        input_ids.push(ent_id);
        words_mask.push(0);
        let enc = model
            .tokenizer
            .encode(label.as_str(), false)
            .map_err(|e| format!("GLiNER Label-Tokenizer-Fehler: {e}"))?;
        for &id in enc.get_ids() {
            input_ids.push(id as i64);
            words_mask.push(0);
        }
    }
    input_ids.push(gliner_sep_id);
    words_mask.push(0);

    // 2. Textwörter anhängen (subtoken_pooling = "first": 1-basierter Wortindex am ersten Subtoken)
    let max_seq_tokens = 382usize; // Sicherheitsgrenze für max_len = 384 inkl. [SEP]
    let mut actual_word_count = 0usize;
    for (w_idx, w) in words.iter().enumerate() {
        let enc = model
            .tokenizer
            .encode(w.word.as_str(), false)
            .map_err(|e| format!("GLiNER Wort-Tokenizer-Fehler: {e}"))?;
        let ids = enc.get_ids();
        if ids.is_empty() {
            continue;
        }
        if input_ids.len() + ids.len() >= max_seq_tokens {
            break;
        }
        actual_word_count += 1;
        for (sub_i, &id) in ids.iter().enumerate() {
            input_ids.push(id as i64);
            words_mask.push(if sub_i == 0 { (w_idx + 1) as i64 } else { 0 });
        }
    }
    if actual_word_count == 0 {
        return Ok(Vec::new());
    }

    input_ids.push(sep_id);
    words_mask.push(0);

    let seq_len = input_ids.len();
    let attention_mask: Vec<i64> = vec![1i64; seq_len];
    let text_lengths: Vec<i64> = vec![actual_word_count as i64];

    // 3. Kandidaten-Spannen aufbauen: [1, num_words * max_width, 2] + span_mask [1, num_words * max_width]
    let num_spans = actual_word_count * max_width;
    let mut span_idx: Vec<i64> = Vec::with_capacity(num_spans * 2);
    let mut span_mask: Vec<bool> = Vec::with_capacity(num_spans);
    for s in 0..actual_word_count {
        for w in 0..max_width {
            let e = s + w;
            if e < actual_word_count {
                span_idx.push(s as i64);
                span_idx.push(e as i64);
                span_mask.push(true);
            } else {
                span_idx.push(0);
                span_idx.push(0);
                span_mask.push(false);
            }
        }
    }

    let t_input_ids = Tensor::from_array(([1usize, seq_len], input_ids))
        .map_err(|e| format!("GLiNER Tensor input_ids: {e}"))?;
    let t_attn_mask = Tensor::from_array(([1usize, seq_len], attention_mask))
        .map_err(|e| format!("GLiNER Tensor attention_mask: {e}"))?;
    let t_words_mask = Tensor::from_array(([1usize, seq_len], words_mask))
        .map_err(|e| format!("GLiNER Tensor words_mask: {e}"))?;
    let t_text_lengths = Tensor::from_array(([1usize, 1usize], text_lengths))
        .map_err(|e| format!("GLiNER Tensor text_lengths: {e}"))?;
    let t_span_idx = Tensor::from_array(([1usize, num_spans, 2usize], span_idx))
        .map_err(|e| format!("GLiNER Tensor span_idx: {e}"))?;
    let t_span_mask = Tensor::from_array(([1usize, num_spans], span_mask))
        .map_err(|e| format!("GLiNER Tensor span_mask: {e}"))?;

    let outputs = model
        .session
        .run(ort::inputs![
            "input_ids" => t_input_ids,
            "attention_mask" => t_attn_mask,
            "words_mask" => t_words_mask,
            "text_lengths" => t_text_lengths,
            "span_idx" => t_span_idx,
            "span_mask" => t_span_mask
        ])
        .map_err(|e| format!("GLiNER ONNX Inferenz-Fehler: {e}"))?;

    let (shape, data) = outputs[0]
        .try_extract_tensor::<f32>()
        .map_err(|e| format!("GLiNER Output-Extraktion fehlgeschlagen: {e}"))?;

    let num_classes = labels.len();
    let expected_elems = num_spans * num_classes;
    if data.len() < expected_elems || !(shape.len() == 3 || shape.len() == 4) {
        return Err(format!("Unerwartete GLiNER Output-Form: {:?}", shape));
    }

    let mut raw_hits: Vec<NerEntity> = Vec::new();
    for s in 0..actual_word_count {
        for w in 0..max_width {
            let e = s + w;
            if e >= actual_word_count {
                continue;
            }
            let span_flat = s * max_width + w;
            let base = span_flat * num_classes;
            let mut best_c = 0usize;
            let mut best_score = 0.0f64;
            for c in 0..num_classes {
                let prob = sigmoid(data[base + c]);
                if prob > best_score {
                    best_score = prob;
                    best_c = c;
                }
            }
            if best_score >= threshold {
                let start_char = words[s].start_char;
                let end_char = words[e].end_char;
                let raw_txt: String = orig_chars[start_char..end_char].iter().collect();
                let trimmed = raw_txt.trim_matches(|c: char| !c.is_alphanumeric());
                if trimmed.len() < 2 {
                    continue;
                }
                // Exakte Offsets nach Trimmen von Rand-Satzzeichen
                let lead = raw_txt
                    .chars()
                    .take_while(|c| !c.is_alphanumeric())
                    .count();
                let trail = raw_txt
                    .chars()
                    .rev()
                    .take_while(|c| !c.is_alphanumeric())
                    .count();
                let adj_s = start_char + lead;
                let adj_e = end_char.saturating_sub(trail);
                if adj_e <= adj_s {
                    continue;
                }
                let final_txt: String = orig_chars[adj_s..adj_e].iter().collect();
                raw_hits.push(NerEntity {
                    start: adj_s,
                    end: adj_e,
                    text: final_txt,
                    label: labels[best_c].clone(),
                    score: (best_score * 1000.0).round() / 1000.0,
                });
            }
        }
    }

    Ok(raw_hits)
}

/// Überlappungsfreie Greedy-Auswahl (höchster Score gewinnt, bei Gleichstand längere Spanne).
pub fn deduplicate_ner_spans(mut hits: Vec<NerEntity>) -> Vec<NerEntity> {
    hits.sort_by(|a, b| {
        b.score
            .partial_cmp(&a.score)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| (b.end - b.start).cmp(&(a.end - a.start)))
    });

    let mut kept: Vec<NerEntity> = Vec::new();
    for hit in hits {
        let overlaps = kept.iter().any(|k| hit.start < k.end && hit.end > k.start);
        if !overlaps {
            kept.push(hit);
        }
    }
    kept.sort_by_key(|h| (h.start, h.end));
    kept
}

#[cfg(feature = "onnx")]
pub fn extract_ner_entities(
    model: &mut LoadedOnnxModel,
    masked_text: &str,
    labels: &[String],
    threshold: f64,
) -> Result<Vec<NerEntity>, String> {
    let clean_labels: Vec<String> = labels
        .iter()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect();
    if clean_labels.is_empty() || masked_text.trim().is_empty() {
        return Ok(Vec::new());
    }

    let orig_chars: Vec<char> = masked_text.chars().collect();
    let paragraphs = split_words_with_offsets(masked_text);

    const MAX_CHUNK_WORDS: usize = 140;
    const OVERLAP_WORDS: usize = 20;

    let mut all_hits: Vec<NerEntity> = Vec::new();
    for para in &paragraphs {
        if para.len() <= MAX_CHUNK_WORDS {
            all_hits.extend(run_gliner_chunk(
                model,
                para,
                &clean_labels,
                threshold,
                &orig_chars,
            )?);
        } else {
            let step = MAX_CHUNK_WORDS - OVERLAP_WORDS;
            let mut offset = 0usize;
            while offset < para.len() {
                let end = (offset + MAX_CHUNK_WORDS).min(para.len());
                let chunk = &para[offset..end];
                all_hits.extend(run_gliner_chunk(
                    model,
                    chunk,
                    &clean_labels,
                    threshold,
                    &orig_chars,
                )?);
                if end == para.len() {
                    break;
                }
                offset += step;
            }
        }
    }

    Ok(deduplicate_ner_spans(all_hits))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splits_words_preserving_exact_unicode_offsets() {
        let text = "Über München sprach Friedrich Schiller\0\0im Jahr 1799.";
        let paras = split_words_with_offsets(text);
        assert_eq!(paras.len(), 2);
        let chars: Vec<char> = text.chars().collect();
        for p in &paras {
            for w in p {
                let got: String = chars[w.start_char..w.end_char].iter().collect();
                assert_eq!(got, w.word);
            }
        }
    }

    #[test]
    fn deduplicates_overlapping_ner_spans_by_score() {
        let hits = vec![
            NerEntity {
                start: 0,
                end: 18,
                text: "Friedrich Schiller".to_string(),
                label: "Person".to_string(),
                score: 0.94,
            },
            NerEntity {
                start: 10,
                end: 18,
                text: "Schiller".to_string(),
                label: "Person".to_string(),
                score: 0.81,
            },
            NerEntity {
                start: 22,
                end: 28,
                text: "Weimar".to_string(),
                label: "Ort".to_string(),
                score: 0.92,
            },
        ];
        let dedup = deduplicate_ner_spans(hits);
        assert_eq!(dedup.len(), 2);
        assert_eq!(dedup[0].text, "Friedrich Schiller");
        assert_eq!(dedup[1].text, "Weimar");
    }
}
