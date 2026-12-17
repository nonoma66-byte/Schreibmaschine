use serde::Serialize;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

#[cfg(feature = "onnx")]
use ort::environment::Environment;
#[cfg(feature = "onnx")]
use ort::session::{builder::GraphOptimizationLevel, Session};
#[cfg(feature = "onnx")]
use tokenizers::Tokenizer;

#[derive(Debug, Serialize)]
pub struct RuntimeInfo {
    pub version: &'static str,
    pub onnx: bool,
    pub capabilities: Vec<&'static str>,
    pub loaded_models: Vec<String>,
}

#[cfg(feature = "onnx")]
pub struct LoadedOnnxModel {
    pub session: Session,
    pub tokenizer: Tokenizer,
    pub id2label: HashMap<usize, String>,
    pub mask_token_id: Option<u32>,
    pub gliner_max_width: usize,
}

/// Verwaltet gecachte ONNX-Sessions und Tokenizer (on-demand laden, per `unload_models` freigeben).
#[derive(Default)]
pub struct OnnxRuntimeState {
    #[cfg(feature = "onnx")]
    env: Option<Environment>,
    #[cfg(feature = "onnx")]
    models: HashMap<String, LoadedOnnxModel>,
    #[cfg(not(feature = "onnx"))]
    loaded_models: Vec<String>,
}

impl OnnxRuntimeState {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn is_onnx_enabled(&self) -> bool {
        cfg!(feature = "onnx")
    }

    pub fn info(&self) -> RuntimeInfo {
        let mut caps = vec!["detect_lang", "classify_text"];
        if self.is_onnx_enabled() {
            caps.extend(["punctuate", "confusables", "ner", "embed"]);
        }
        #[cfg(feature = "onnx")]
        let loaded_models: Vec<String> = self.models.keys().cloned().collect();
        #[cfg(not(feature = "onnx"))]
        let loaded_models = self.loaded_models.clone();

        RuntimeInfo {
            version: env!("CARGO_PKG_VERSION"),
            onnx: self.is_onnx_enabled(),
            capabilities: caps,
            loaded_models,
        }
    }

    pub fn unload_all(&mut self) -> usize {
        #[cfg(feature = "onnx")]
        {
            let count = self.models.len();
            self.models.clear();
            count
        }
        #[cfg(not(feature = "onnx"))]
        {
            let count = self.loaded_models.len();
            self.loaded_models.clear();
            count
        }
    }

    #[cfg(feature = "onnx")]
    pub fn get_or_load_model(&mut self, model_dir_str: &str) -> Result<&mut LoadedOnnxModel, String> {
        let key = model_dir_str.trim().to_string();
        if key.is_empty() {
            return Err("Kein Modellverzeichnis (model_dir) angegeben.".to_string());
        }
        if self.env.is_none() {
            let env = ort::init()
                .with_name("text-core-sidecar")
                .build()
                .map_err(|e| format!("ONNX-Umgebung konnte nicht initialisiert werden: {e}"))?;
            self.env = Some(env);
        }
        let env_ref = self
            .env
            .as_ref()
            .ok_or_else(|| "ONNX-Umgebung nicht verfügbar.".to_string())?;
        if !self.models.contains_key(&key) {
            let loaded = load_model_from_dir(env_ref, Path::new(&key))?;
            self.models.insert(key.clone(), loaded);
        }
        self.models
            .get_mut(&key)
            .ok_or_else(|| "Interner Cache-Fehler beim Laden des ONNX-Modells.".to_string())
    }
}

#[cfg(feature = "onnx")]
fn resolve_onnx_file(model_dir: &Path) -> Result<PathBuf, String> {
    let candidates = [
        "model_int8.onnx",
        "model_quantized.onnx",
        "model.onnx",
        "onnx/model_int8.onnx",
        "onnx/model_quantized.onnx",
        "onnx/model.onnx",
    ];
    for rel in candidates {
        let p = model_dir.join(rel);
        if p.is_file() {
            return Ok(p);
        }
    }
    Err(format!(
        "Keine ONNX-Modelldatei (model_int8.onnx / model_quantized.onnx) gefunden in: {}",
        model_dir.display()
    ))
}

#[cfg(feature = "onnx")]
fn parse_id2label(model_dir: &Path) -> HashMap<usize, String> {
    let mut map = HashMap::new();
    let cfg_path = model_dir.join("config.json");
    let Ok(raw) = std::fs::read_to_string(&cfg_path) else {
        return map;
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return map;
    };
    if let Some(obj) = val.get("id2label").and_then(|v| v.as_object()) {
        for (k, v) in obj {
            if let (Ok(idx), Some(label)) = (k.parse::<usize>(), v.as_str()) {
                map.insert(idx, label.to_string());
            }
        }
    }
    map
}

#[cfg(feature = "onnx")]
fn default_intra_threads() -> usize {
    let logical = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(4);
    (logical / 2).clamp(2, 6)
}

#[cfg(feature = "onnx")]
fn load_model_from_dir(env: &Environment, model_dir: &Path) -> Result<LoadedOnnxModel, String> {
    if !model_dir.is_dir() {
        return Err(format!(
            "Modellverzeichnis existiert nicht: {}",
            model_dir.display()
        ));
    }
    let onnx_path = resolve_onnx_file(model_dir)?;
    let tok_path = model_dir.join("tokenizer.json");
    if !tok_path.is_file() {
        return Err(format!(
            "tokenizer.json fehlt in: {}",
            model_dir.display()
        ));
    }

    let mut tokenizer = Tokenizer::from_file(&tok_path)
        .map_err(|e| format!("Tokenizer konnte nicht geladen werden: {e}"))?;
    // Keine implizite Padding-Verlängerung bei Single-Sequence-Inferenz
    tokenizer.with_padding(None);

    let mask_token_id = tokenizer
        .token_to_id("[MASK]")
        .or_else(|| tokenizer.token_to_id("<mask>"));

    let threads = default_intra_threads();
    let session = Session::builder(env)
        .map_err(|e| format!("ONNX Session-Builder Fehler: {e}"))?
        .with_optimization_level(GraphOptimizationLevel::Level3)
        .map_err(|e| format!("ONNX Optimization-Level Fehler: {e}"))?
        .with_intra_threads(threads)
        .map_err(|e| format!("ONNX Thread-Konfiguration Fehler: {e}"))?
        .commit_from_file(&onnx_path)
        .map_err(|e| format!("ONNX-Modell konnte nicht geladen werden ({}): {e}", onnx_path.display()))?;

    let id2label = parse_id2label(model_dir);
    let gliner_max_width = parse_gliner_max_width(model_dir);

    Ok(LoadedOnnxModel {
        session,
        tokenizer,
        id2label,
        mask_token_id,
        gliner_max_width,
    })
}

#[cfg(feature = "onnx")]
fn parse_gliner_max_width(model_dir: &Path) -> usize {
    let cfg_path = model_dir.join("gliner_config.json");
    let Ok(raw) = std::fs::read_to_string(&cfg_path) else {
        return 12;
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return 12;
    };
    val.get("max_width")
        .and_then(|v| v.as_u64())
        .map(|n| (n as usize).clamp(1, 24))
        .unwrap_or(12)
}
