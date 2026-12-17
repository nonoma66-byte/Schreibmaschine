use serde::Serialize;
use std::collections::HashMap;

#[cfg(feature = "onnx")]
use crate::onnx_runtime::LoadedOnnxModel;
#[cfg(feature = "onnx")]
use crate::protocol::ConfusableItem;
#[cfg(feature = "onnx")]
use ort::value::Tensor;

/// Ergebnis eines einzelnen Kontext-Vergleichs im Verwechslungs-Radar (T4).
#[derive(Debug, Clone, Serialize)]
pub struct ConfusableResult {
    pub idx: usize,
    pub best_word: String,
    pub best_prob: f64,
    pub original_prob: f64,
    pub scores: HashMap<String, f64>,
    pub skipped: bool,
}

#[cfg(feature = "onnx")]
fn softmax_candidates(logits: &[f32], candidates: &[(String, usize)]) -> Vec<(String, f64)> {
    if candidates.is_empty() {
        return Vec::new();
    }
    let max_val = candidates
        .iter()
        .map(|(_, id)| logits[*id])
        .fold(f32::NEG_INFINITY, f32::max);
    let exps: Vec<f64> = candidates
        .iter()
        .map(|(_, id)| ((logits[*id] - max_val) as f64).exp())
        .collect();
    let sum: f64 = exps.iter().sum();
    candidates
        .iter()
        .zip(exps)
        .map(|((w, _), e)| {
            let p = if sum > 0.0 { e / sum } else { 0.0 };
            (w.clone(), (p * 10000.0).round() / 10000.0)
        })
        .collect()
}

#[cfg(feature = "onnx")]
fn resolve_single_token_id(model: &LoadedOnnxModel, word: &str) -> Option<usize> {
    // 1. Direkter Vocab-Treffer (exakte Groß-/Kleinschreibung, z. B. "dass", "Dass", "seid", "seit")
    if let Some(id) = model.tokenizer.token_to_id(word) {
        return Some(id as usize);
    }
    // 2. Fallback: Kleinschreibung prüfen, falls am Satzanfang nicht separat im Vocab
    let lower = word.to_lowercase();
    if lower != word {
        if let Some(id) = model.tokenizer.token_to_id(&lower) {
            return Some(id as usize);
        }
    }
    None
}

#[cfg(feature = "onnx")]
pub fn evaluate_confusables(
    model: &mut LoadedOnnxModel,
    items: &[ConfusableItem],
) -> Result<Vec<ConfusableResult>, String> {
    let mask_id = model
        .mask_token_id
        .ok_or_else(|| "Modell-Tokenizer enthält kein [MASK]-Token (T4).".to_string())?;

    let mut results = Vec::with_capacity(items.len());

    for item in items {
        // Kandidaten-Wörter sammeln (Original + Alternativen) und prüfen, ob sie als Einzel-Token im Vocab stehen
        let mut candidate_ids: Vec<(String, usize)> = Vec::new();
        let Some(orig_tok_id) = resolve_single_token_id(model, &item.original) else {
            results.push(ConfusableResult {
                idx: item.idx,
                best_word: item.original.clone(),
                best_prob: 1.0,
                original_prob: 1.0,
                scores: HashMap::new(),
                skipped: true,
            });
            continue;
        };
        candidate_ids.push((item.original.clone(), orig_tok_id));
        for alt in &item.alternatives {
            if let Some(alt_id) = resolve_single_token_id(model, alt) {
                if !candidate_ids.iter().any(|(w, _)| w == alt) {
                    candidate_ids.push((alt.clone(), alt_id));
                }
            }
        }
        if candidate_ids.len() < 2 {
            results.push(ConfusableResult {
                idx: item.idx,
                best_word: item.original.clone(),
                best_prob: 1.0,
                original_prob: 1.0,
                scores: HashMap::new(),
                skipped: true,
            });
            continue;
        }

        let encoding = model
            .tokenizer
            .encode(item.sentence_masked.as_str(), true)
            .map_err(|e| format!("Tokenizer-Fehler (T4): {e}"))?;

        let raw_ids = encoding.get_ids();
        let Some(mask_pos) = raw_ids.iter().position(|&id| id == mask_id) else {
            results.push(ConfusableResult {
                idx: item.idx,
                best_word: item.original.clone(),
                best_prob: 1.0,
                original_prob: 1.0,
                scores: HashMap::new(),
                skipped: true,
            });
            continue;
        };

        // DistilBERT max_position_embeddings = 512: bei sehr langen Sätzen sauber auf Fenster um [MASK] zuschneiden
        let seq_len = raw_ids.len();
        let (slice_start, slice_end, local_mask_pos) = if seq_len <= 510 {
            (0, seq_len, mask_pos)
        } else {
            let half = 250usize;
            let s = mask_pos.saturating_sub(half);
            let e = (s + 500).min(seq_len);
            (s, e, mask_pos - s)
        };

        let ids: Vec<i64> = raw_ids[slice_start..slice_end]
            .iter()
            .map(|&id| id as i64)
            .collect();
        let mask: Vec<i64> = encoding.get_attention_mask()[slice_start..slice_end]
            .iter()
            .map(|&m| m as i64)
            .collect();
        let eff_len = ids.len();

        let input_ids_tensor = Tensor::from_array(([1usize, eff_len], ids))
            .map_err(|e| format!("Tensor-Fehler input_ids (T4): {e}"))?;
        let mask_tensor = Tensor::from_array(([1usize, eff_len], mask))
            .map_err(|e| format!("Tensor-Fehler attention_mask (T4): {e}"))?;

        let outputs = model
            .session
            .run(ort::inputs![
                "input_ids" => input_ids_tensor,
                "attention_mask" => mask_tensor
            ])
            .map_err(|e| format!("ONNX Inferenz-Fehler (T4): {e}"))?;

        let (shape, data) = outputs[0]
            .try_extract_tensor::<f32>()
            .map_err(|e| format!("ONNX Output-Extraktion fehlgeschlagen (T4): {e}"))?;

        if shape.len() != 3 || (shape[1] as usize) <= local_mask_pos {
            return Err(format!("Unerwartete Output-Form (T4): {:?}", shape));
        }
        let vocab_size = shape[2] as usize;
        if candidate_ids.iter().any(|(_, tid)| *tid >= vocab_size) {
            return Err("Kandidaten-Token-ID außerhalb der Vokabulargröße (T4).".to_string());
        }

        let base = local_mask_pos * vocab_size;
        let mask_logits = &data[base..base + vocab_size];
        let mut probs = softmax_candidates(mask_logits, &candidate_ids);
        probs.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap_or(std::cmp::Ordering::Equal));

        let (best_word, best_prob) = probs[0].clone();
        let original_prob = probs
            .iter()
            .find(|(w, _)| w == &item.original)
            .map(|(_, p)| *p)
            .unwrap_or(0.0);
        let scores: HashMap<String, f64> = probs.into_iter().collect();

        results.push(ConfusableResult {
            idx: item.idx,
            best_word,
            best_prob,
            original_prob,
            scores,
            skipped: false,
        });
    }

    Ok(results)
}
