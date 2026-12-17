#[cfg(feature = "onnx")]
use crate::onnx_runtime::LoadedOnnxModel;
#[cfg(feature = "onnx")]
use ort::value::Tensor;

/// L2-Normalisierung eines Embedding-Vektors (in-place).
pub fn l2_normalize(vec: &mut [f32]) {
    let norm_sq: f64 = vec.iter().map(|&v| (v as f64) * (v as f64)).sum();
    let norm = norm_sq.sqrt();
    if norm > 1e-12 {
        let inv = (1.0 / norm) as f32;
        for v in vec.iter_mut() {
            *v *= inv;
        }
    }
}

/// Berechnet L2-normalisierte Satz-/Absatz-Embeddings (Mean-Pooling über `last_hidden_state`
/// bzw. direktes 2D-Embedding) für eine Liste von Texten.
#[cfg(feature = "onnx")]
pub fn embed_texts(
    model: &mut LoadedOnnxModel,
    texts: &[String],
) -> Result<(Vec<Vec<f32>>, usize), String> {
    if texts.is_empty() {
        return Ok((Vec::new(), 0));
    }

    let wants_token_type_ids = model
        .session
        .inputs()
        .iter()
        .any(|inp| inp.name() == "token_type_ids");

    const MAX_TOKENS: usize = 256;
    let mut embeddings: Vec<Vec<f32>> = Vec::with_capacity(texts.len());
    let mut dim = 0usize;

    for raw in texts {
        let trimmed = raw.trim();
        if trimmed.is_empty() {
            embeddings.push(Vec::new());
            continue;
        }

        let encoding = model
            .tokenizer
            .encode(trimmed, true)
            .map_err(|e| format!("Tokenizer-Fehler (T5): {e}"))?;

        let raw_ids = encoding.get_ids();
        let raw_mask = encoding.get_attention_mask();
        let seq_len = raw_ids.len().min(MAX_TOKENS);
        if seq_len == 0 {
            embeddings.push(Vec::new());
            continue;
        }

        let ids: Vec<i64> = raw_ids[..seq_len].iter().map(|&x| x as i64).collect();
        let mask: Vec<i64> = raw_mask[..seq_len].iter().map(|&x| x as i64).collect();

        let t_ids = Tensor::from_array(([1usize, seq_len], ids))
            .map_err(|e| format!("Tensor-Fehler input_ids (T5): {e}"))?;
        let t_mask = Tensor::from_array(([1usize, seq_len], mask.clone()))
            .map_err(|e| format!("Tensor-Fehler attention_mask (T5): {e}"))?;

        let outputs = if wants_token_type_ids {
            let tti: Vec<i64> = vec![0i64; seq_len];
            let t_tti = Tensor::from_array(([1usize, seq_len], tti))
                .map_err(|e| format!("Tensor-Fehler token_type_ids (T5): {e}"))?;
            model
                .session
                .run(ort::inputs![
                    "input_ids" => t_ids,
                    "attention_mask" => t_mask,
                    "token_type_ids" => t_tti
                ])
                .map_err(|e| format!("ONNX Inferenz-Fehler (T5): {e}"))?
        } else {
            model
                .session
                .run(ort::inputs![
                    "input_ids" => t_ids,
                    "attention_mask" => t_mask
                ])
                .map_err(|e| format!("ONNX Inferenz-Fehler (T5): {e}"))?
        };

        let (shape, data) = outputs[0]
            .try_extract_tensor::<f32>()
            .map_err(|e| format!("ONNX Output-Extraktion fehlgeschlagen (T5): {e}"))?;

        let mut pooled: Vec<f32> = if shape.len() == 3 {
            let out_seq = (shape[1] as usize).min(seq_len);
            let hidden = shape[2] as usize;
            dim = hidden;
            let mut acc = vec![0.0f64; hidden];
            let mut weight_sum = 0.0f64;
            for t in 0..out_seq {
                let w = if mask[t] > 0 { 1.0 } else { 0.0 };
                if w <= 0.0 {
                    continue;
                }
                weight_sum += w;
                let base = t * hidden;
                for h in 0..hidden {
                    acc[h] += (data[base + h] as f64) * w;
                }
            }
            let denom = if weight_sum > 0.0 { weight_sum } else { 1.0 };
            acc.into_iter().map(|v| (v / denom) as f32).collect()
        } else if shape.len() == 2 {
            let hidden = shape[1] as usize;
            dim = hidden;
            data[..hidden].to_vec()
        } else {
            return Err(format!("Unerwartete Embedding-Output-Form (T5): {:?}", shape));
        };

        l2_normalize(&mut pooled);
        // Kompakt runden für schlankes JSON
        for v in &mut pooled {
            *v = (*v * 10000.0).round() / 10000.0;
        }
        embeddings.push(pooled);
    }

    Ok((embeddings, dim))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn l2_normalizes_vectors_to_unit_length() {
        let mut v = vec![3.0f32, 4.0f32];
        l2_normalize(&mut v);
        assert!((v[0] - 0.6).abs() < 1e-6);
        assert!((v[1] - 0.8).abs() < 1e-6);
    }
}
