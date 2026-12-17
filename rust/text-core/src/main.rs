mod confusables;
mod embed;
mod lang;
mod ner;
mod onnx_runtime;
mod protocol;
mod punct;

use onnx_runtime::OnnxRuntimeState;
use protocol::{Request, Response};
use serde_json::json;
use std::io::{self, BufRead, Write};

fn handle_request(req: Request, rt: &mut OnnxRuntimeState) -> (Response, bool) {
    match req.cmd.as_str() {
        "ping" => (
            Response::ok(
                req.id,
                json!({
                    "pong": true,
                    "version": env!("CARGO_PKG_VERSION"),
                }),
            ),
            false,
        ),
        "info" => (
            Response::ok(req.id, serde_json::to_value(rt.info()).unwrap_or_default()),
            false,
        ),
        "detect_lang" => {
            let spans = lang::detect_foreign_spans(
                &req.text,
                &req.default_lang,
                req.min_words,
                req.min_chars,
                req.min_confidence,
            );
            (Response::ok(req.id, json!({ "spans": spans })), false)
        }
        "classify_text" => {
            let cls = lang::classify_text(&req.text);
            (
                Response::ok(req.id, serde_json::to_value(cls).unwrap_or_default()),
                false,
            )
        }
        "punctuate" => {
            #[cfg(feature = "onnx")]
            {
                let Some(ref model_dir) = req.model_dir else {
                    return (
                        Response::err(req.id, "Parameter 'model_dir' fehlt für 'punctuate'."),
                        false,
                    );
                };
                match rt.get_or_load_model(model_dir) {
                    Ok(model) => match punct::predict_punctuation(model, &req.text) {
                        Ok(predictions) => (
                            Response::ok(req.id, json!({ "predictions": predictions })),
                            false,
                        ),
                        Err(e) => (Response::err(req.id, e), false),
                    },
                    Err(e) => (Response::err(req.id, e), false),
                }
            }
            #[cfg(not(feature = "onnx"))]
            {
                (
                    Response::err(
                        req.id,
                        "Befehl 'punctuate' benötigt ein Sidecar mit ONNX-Unterstützung.",
                    ),
                    false,
                )
            }
        }
        "confusables" => {
            #[cfg(feature = "onnx")]
            {
                let Some(ref model_dir) = req.model_dir else {
                    return (
                        Response::err(req.id, "Parameter 'model_dir' fehlt für 'confusables'."),
                        false,
                    );
                };
                match rt.get_or_load_model(model_dir) {
                    Ok(model) => match confusables::evaluate_confusables(model, &req.items) {
                        Ok(results) => (
                            Response::ok(req.id, json!({ "results": results })),
                            false,
                        ),
                        Err(e) => (Response::err(req.id, e), false),
                    },
                    Err(e) => (Response::err(req.id, e), false),
                }
            }
            #[cfg(not(feature = "onnx"))]
            {
                (
                    Response::err(
                        req.id,
                        "Befehl 'confusables' benötigt ein Sidecar mit ONNX-Unterstützung.",
                    ),
                    false,
                )
            }
        }
        "unload_models" => {
            let unloaded = rt.unload_all();
            (Response::ok(req.id, json!({ "unloaded": unloaded })), false)
        }
        "shutdown" => {
            rt.unload_all();
            (Response::ok(req.id, json!({ "shutdown": true })), true)
        }
        "ner" => {
            #[cfg(feature = "onnx")]
            {
                let Some(ref model_dir) = req.model_dir else {
                    return (
                        Response::err(req.id, "Parameter 'model_dir' fehlt für 'ner'."),
                        false,
                    );
                };
                let threshold = req.threshold.unwrap_or(0.45);
                match rt.get_or_load_model(model_dir) {
                    Ok(model) => {
                        match ner::extract_ner_entities(model, &req.text, &req.labels, threshold) {
                            Ok(entities) => (
                                Response::ok(req.id, json!({ "entities": entities })),
                                false,
                            ),
                            Err(e) => (Response::err(req.id, e), false),
                        }
                    }
                    Err(e) => (Response::err(req.id, e), false),
                }
            }
            #[cfg(not(feature = "onnx"))]
            {
                (
                    Response::err(
                        req.id,
                        "Befehl 'ner' benötigt ein Sidecar mit ONNX-Unterstützung.",
                    ),
                    false,
                )
            }
        }
        "embed" => {
            #[cfg(feature = "onnx")]
            {
                let Some(ref model_dir) = req.model_dir else {
                    return (
                        Response::err(req.id, "Parameter 'model_dir' fehlt für 'embed'."),
                        false,
                    );
                };
                match rt.get_or_load_model(model_dir) {
                    Ok(model) => match embed::embed_texts(model, &req.texts) {
                        Ok((embeddings, dim)) => (
                            Response::ok(
                                req.id,
                                json!({ "embeddings": embeddings, "dim": dim }),
                            ),
                            false,
                        ),
                        Err(e) => (Response::err(req.id, e), false),
                    },
                    Err(e) => (Response::err(req.id, e), false),
                }
            }
            #[cfg(not(feature = "onnx"))]
            {
                (
                    Response::err(
                        req.id,
                        "Befehl 'embed' benötigt ein Sidecar mit ONNX-Unterstützung.",
                    ),
                    false,
                )
            }
        }
        other => (
            Response::err(req.id, format!("Unbekannter Befehl: '{other}'")),
            false,
        ),
    }
}

fn main() {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    let mut rt = OnnxRuntimeState::new();

    for line_res in stdin.lock().lines() {
        let line = match line_res {
            Ok(l) => l,
            Err(err) => {
                eprintln!("[text-core-sidecar] stdin-Lesefehler: {err}");
                break;
            }
        };
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }

        let (resp, should_exit) = match serde_json::from_str::<Request>(trimmed) {
            Ok(req) => handle_request(req, &mut rt),
            Err(err) => (
                Response::err(0, format!("Ungültiges JSON-Request: {err}")),
                false,
            ),
        };

        if let Ok(serialized) = serde_json::to_string(&resp) {
            if writeln!(out, "{serialized}").is_err() || out.flush().is_err() {
                break;
            }
        }
        if should_exit {
            break;
        }
    }
}
