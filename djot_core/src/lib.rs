use jotdown::{AttributeKind, Attributes, Container, Event, Parser};
use pyo3::prelude::*;
use std::cmp::Reverse;
use std::collections::HashMap;

/// Ein einzelner geparster Djot-Span mit Zeichen-Indizes (oder UTF-16-Offsets für Qt).
#[pyclass(frozen, get_all)]
#[derive(Clone, Debug)]
pub struct DjotSpan {
    /// Typ des Spans, z. B. "strong", "emphasis", "heading_1", "div", "raw_block", "image", "table".
    pub kind: String,
    /// Inklusiver Start-Index im Eingabetext (Unicode-Zeichen oder UTF-16-Code-Units).
    pub start: usize,
    /// Exklusiver End-Index im Eingabetext (Unicode-Zeichen oder UTF-16-Code-Units).
    pub end: usize,
    /// Inklusiver Start-Index des inneren Inhalts (nach öffnender Syntax-Markierung).
    pub content_start: usize,
    /// Exklusiver End-Index des inneren Inhalts (vor schließender Syntax-Markierung).
    pub content_end: usize,
    /// Extrahierte Attribute (z. B. "class", "id", "format", "lang", "url", "label", Key-Value-Paare).
    pub attrs: HashMap<String, String>,
}

#[pymethods]
impl DjotSpan {
    fn __repr__(&self) -> String {
        format!(
            "DjotSpan(kind={:?}, start={}, end={}, content_start={}, content_end={}, attrs={:?})",
            self.kind, self.start, self.end, self.content_start, self.content_end, self.attrs
        )
    }
}

/// Erstellt eine O(N)-Lookup-Tabelle von UTF-8-Byte-Index -> Zeichen- bzw. UTF-16-Index.
fn build_offset_map(text: &str, utf16: bool) -> Vec<usize> {
    let mut map = vec![0usize; text.len() + 1];
    let mut pos = 0usize;
    for (byte_idx, ch) in text.char_indices() {
        let next_byte = byte_idx + ch.len_utf8();
        for slot in &mut map[byte_idx..next_byte] {
            *slot = pos;
        }
        pos += if utf16 { ch.len_utf16() } else { 1 };
    }
    map[text.len()] = pos;
    map
}

/// Erkennt optionales YAML-Frontmatter am Dokumentanfang (`---\n...\n---`).
/// Gibt `(content_start_byte, content_end_byte, total_end_byte)` zurück.
fn detect_frontmatter(text: &str) -> Option<(usize, usize, usize)> {
    let bytes = text.as_bytes();
    if !bytes.starts_with(b"---") {
        return None;
    }

    // Erste Zeile muss nach "---" nur horizontale Leerzeichen und Zeilenumbruch enthalten.
    let mut i = 3;
    while i < bytes.len() && (bytes[i] == b' ' || bytes[i] == b'\t') {
        i += 1;
    }
    let content_start = if i < bytes.len() && bytes[i] == b'\n' {
        i + 1
    } else if i + 1 < bytes.len() && bytes[i] == b'\r' && bytes[i + 1] == b'\n' {
        i + 2
    } else {
        return None;
    };

    // Suche schließende Zeile ("---" oder "...").
    let mut line_start = content_start;
    while line_start <= bytes.len() {
        let mut line_end = line_start;
        while line_end < bytes.len() && bytes[line_end] != b'\n' {
            line_end += 1;
        }
        let raw_line = if line_end > line_start && bytes[line_end - 1] == b'\r' {
            &text[line_start..line_end - 1]
        } else {
            &text[line_start..line_end]
        };
        let trimmed = raw_line.trim_end_matches(|c| c == ' ' || c == '\t');
        if trimmed == "---" || trimmed == "..." {
            let total_end = if line_end < bytes.len() && bytes[line_end] == b'\n' {
                line_end + 1
            } else {
                line_end
            };
            return Some((content_start, line_start, total_end));
        }
        if line_end >= bytes.len() {
            break;
        }
        line_start = line_end + 1;
    }

    None
}

fn extract_attrs(attrs: &Attributes<'_>) -> HashMap<String, String> {
    let mut out: HashMap<String, String> = HashMap::new();
    let mut classes: Vec<String> = Vec::new();

    for (kind, val) in attrs.iter() {
        let v = val.to_string();
        match kind {
            AttributeKind::Class => {
                for token in v.split_whitespace() {
                    if !token.is_empty() && !classes.iter().any(|c| c == token) {
                        classes.push(token.to_string());
                    }
                }
            }
            AttributeKind::Id => {
                out.insert("id".to_string(), v);
            }
            AttributeKind::Pair { key } => {
                out.insert(key.to_string(), v);
            }
            AttributeKind::Comment => {}
        }
    }

    if !classes.is_empty() {
        out.insert("class".to_string(), classes.join(" "));
    }

    out
}

fn add_class(attrs: &mut HashMap<String, String>, class_name: &str) {
    let trimmed = class_name.trim();
    if trimmed.is_empty() {
        return;
    }
    let mut classes: Vec<String> = attrs
        .get("class")
        .map(|s| s.split_whitespace().map(|t| t.to_string()).collect())
        .unwrap_or_default();
    for token in trimmed.split_whitespace() {
        if !classes.iter().any(|c| c == token) {
            classes.push(token.to_string());
        }
    }
    if !classes.is_empty() {
        attrs.insert("class".to_string(), classes.join(" "));
    }
}

fn container_to_kind_and_attrs(
    container: &Container<'_>,
    raw_attrs: &Attributes<'_>,
) -> (String, HashMap<String, String>) {
    let mut attrs = extract_attrs(raw_attrs);
    let kind = match container {
        Container::Document => "document".to_string(),
        Container::Blockquote => "blockquote".to_string(),
        Container::List { .. } => "list".to_string(),
        Container::ListItem => "list_item".to_string(),
        Container::TaskListItem { checked } => {
            attrs.insert("checked".to_string(), checked.to_string());
            "task_list_item".to_string()
        }
        Container::DescriptionList => "definition_list".to_string(),
        Container::DescriptionTerm => "definition_term".to_string(),
        Container::DescriptionDetails => "definition_details".to_string(),
        Container::Footnote { label } => {
            attrs.insert("label".to_string(), label.to_string());
            "footnote_def".to_string()
        }
        Container::Section { id } => {
            if !id.is_empty() && !attrs.contains_key("id") {
                attrs.insert("id".to_string(), id.to_string());
            }
            "section".to_string()
        }
        Container::Div { class } => {
            add_class(&mut attrs, class);
            "div".to_string()
        }
        Container::Paragraph => "paragraph".to_string(),
        Container::Heading { level, id, .. } => {
            if !id.is_empty() && !attrs.contains_key("id") {
                attrs.insert("id".to_string(), id.to_string());
            }
            format!("heading_{}", level)
        }
        Container::Table => "table".to_string(),
        Container::TableRow { head } => {
            if *head {
                attrs.insert("head".to_string(), "true".to_string());
            }
            "table_row".to_string()
        }
        Container::TableCell { .. } => "table_cell".to_string(),
        Container::Caption => "caption".to_string(),
        Container::CodeBlock { language } => {
            if !language.is_empty() {
                attrs.insert("lang".to_string(), language.to_string());
            }
            "code_block".to_string()
        }
        Container::RawBlock { format } => {
            attrs.insert("format".to_string(), format.to_string());
            "raw_block".to_string()
        }
        Container::Link(url, _) => {
            attrs.insert("url".to_string(), url.to_string());
            "link".to_string()
        }
        Container::Image(url, _) => {
            attrs.insert("url".to_string(), url.to_string());
            "image".to_string()
        }
        Container::Span => "span".to_string(),
        Container::Verbatim => "verbatim".to_string(),
        Container::Math { display } => {
            if *display {
                "display_math".to_string()
            } else {
                "inline_math".to_string()
            }
        }
        Container::RawInline { format } => {
            attrs.insert("format".to_string(), format.to_string());
            "raw_inline".to_string()
        }
        Container::Subscript => "subscript".to_string(),
        Container::Superscript => "superscript".to_string(),
        Container::Insert => "insert".to_string(),
        Container::Delete => "delete".to_string(),
        Container::Strong => "strong".to_string(),
        Container::Emphasis => "emphasis".to_string(),
        Container::Mark => "mark".to_string(),
        Container::LinkDefinition { label } => {
            attrs.insert("label".to_string(), label.to_string());
            "link_definition".to_string()
        }
    };
    (kind, attrs)
}

struct OpenSpan {
    kind: String,
    attrs: HashMap<String, String>,
    start_byte: usize,
    open_end_byte: usize,
}

/// Parst einen Djot-Text über `jotdown` und liefert eine deterministisch sortierte Liste von `DjotSpan`.
///
/// * `utf16 = False` (Standard): Unicode-Zeichen-Indizes (exakt passend zu Python `text[s.start:s.end]`).
/// * `utf16 = True`: UTF-16-Code-Unit-Offsets (exakt passend zu Qt `QTextCursor.position()`).
#[pyfunction]
#[pyo3(signature = (text, utf16 = false))]
fn parse_spans(text: &str, utf16: bool) -> Vec<DjotSpan> {
    let offset_map = build_offset_map(text, utf16);
    let mut spans: Vec<DjotSpan> = Vec::new();

    let body_start = if let Some((fm_c_start, fm_c_end, fm_total_end)) = detect_frontmatter(text) {
        spans.push(DjotSpan {
            kind: "frontmatter".to_string(),
            start: offset_map[0],
            end: offset_map[fm_total_end],
            content_start: offset_map[fm_c_start],
            content_end: offset_map[fm_c_end],
            attrs: HashMap::new(),
        });
        fm_total_end
    } else {
        0
    };

    let body = &text[body_start..];
    let mut stack: Vec<OpenSpan> = Vec::new();

    for (event, range) in Parser::new(body).into_offset_iter() {
        let abs_start = (body_start + range.start).min(text.len());
        let abs_end = (body_start + range.end).min(text.len());

        match event {
            Event::Start(container, raw_attrs) => {
                let (kind, attrs) = container_to_kind_and_attrs(&container, &raw_attrs);
                stack.push(OpenSpan {
                    kind,
                    attrs,
                    start_byte: abs_start,
                    open_end_byte: abs_end,
                });
            }
            Event::End(_) => {
                if let Some(open) = stack.pop() {
                    let start_b = open.start_byte;
                    let end_b = abs_end.max(start_b);
                    let c_start_b = open.open_end_byte.clamp(start_b, end_b);
                    let c_end_b = abs_start.clamp(c_start_b, end_b);

                    spans.push(DjotSpan {
                        kind: open.kind,
                        start: offset_map[start_b],
                        end: offset_map[end_b],
                        content_start: offset_map[c_start_b],
                        content_end: offset_map[c_end_b],
                        attrs: open.attrs,
                    });
                }
            }
            Event::FootnoteReference(label) => {
                let mut attrs = HashMap::new();
                attrs.insert("label".to_string(), label.to_string());
                spans.push(DjotSpan {
                    kind: "footnote_ref".to_string(),
                    start: offset_map[abs_start],
                    end: offset_map[abs_end],
                    content_start: offset_map[abs_start],
                    content_end: offset_map[abs_end],
                    attrs,
                });
            }
            Event::ThematicBreak(raw_attrs) => {
                let attrs = extract_attrs(&raw_attrs);
                spans.push(DjotSpan {
                    kind: "thematic_break".to_string(),
                    start: offset_map[abs_start],
                    end: offset_map[abs_end],
                    content_start: offset_map[abs_start],
                    content_end: offset_map[abs_end],
                    attrs,
                });
            }
            _ => {}
        }
    }

    // Deterministische Sortierung: aufsteigend nach start, bei gleichem start äußerer/längerer Span zuerst.
    spans.sort_by_key(|s| (s.start, Reverse(s.end), s.kind.clone()));
    spans
}

/// Rendert Djot-Quelltext (nach optionalem YAML-Frontmatter) blitzschnell über `jotdown` zu HTML.
#[pyfunction]
fn render_html(text: &str) -> String {
    if text.is_empty() {
        return String::new();
    }
    let body = match detect_frontmatter(text) {
        Some((_c_start, _c_end, total_end)) => &text[total_end..],
        None => text,
    };
    jotdown::html::render_to_string(Parser::new(body))
}

#[pymodule]
fn djot_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<DjotSpan>()?;
    m.add_function(wrap_pyfunction!(parse_spans, m)?)?;
    m.add_function(wrap_pyfunction!(render_html, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
