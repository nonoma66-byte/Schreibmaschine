use serde::{Deserialize, Serialize};
use serde_json::Value;

/// Einzelner Kandidat für den Kontext-Vergleich im Verwechslungs-Radar (T4).
#[derive(Debug, Clone, Deserialize)]
pub struct ConfusableItem {
    pub idx: usize,
    pub sentence_masked: String,
    pub original: String,
    pub alternatives: Vec<String>,
}

/// Eingehende JSON-Lines-Anfrage über stdin.
#[derive(Debug, Deserialize)]
pub struct Request {
    pub id: u64,
    pub cmd: String,
    #[serde(default)]
    pub text: String,
    #[serde(default = "default_lang")]
    pub default_lang: String,
    #[serde(default = "default_min_words")]
    pub min_words: usize,
    #[serde(default = "default_min_chars")]
    pub min_chars: usize,
    #[serde(default = "default_min_confidence")]
    pub min_confidence: f64,
    #[serde(default)]
    pub model_dir: Option<String>,
    #[serde(default)]
    pub items: Vec<ConfusableItem>,
    #[serde(default)]
    pub labels: Vec<String>,
    #[serde(default)]
    pub texts: Vec<String>,
    #[serde(default)]
    pub threshold: Option<f64>,
}

fn default_lang() -> String {
    "de".to_string()
}

fn default_min_words() -> usize {
    3
}

fn default_min_chars() -> usize {
    18
}

fn default_min_confidence() -> f64 {
    0.58
}

/// Ausgehende JSON-Lines-Antwort über stdout.
#[derive(Debug, Serialize)]
pub struct Response {
    pub id: u64,
    pub ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

impl Response {
    pub fn ok(id: u64, result: Value) -> Self {
        Self {
            id,
            ok: true,
            result: Some(result),
            error: None,
        }
    }

    pub fn err(id: u64, message: impl Into<String>) -> Self {
        Self {
            id,
            ok: false,
            result: None,
            error: Some(message.into()),
        }
    }
}
