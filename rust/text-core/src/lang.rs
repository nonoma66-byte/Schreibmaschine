use serde::Serialize;
use std::collections::HashMap;

/// Erkannte fremdsprachige Textspanne mit exakten Unicode-Zeichen-Offsets (kompatibel mit Python/Qt).
#[derive(Debug, Clone, Serialize)]
pub struct LanguageSpan {
    pub start: usize,
    pub end: usize,
    pub length: usize,
    pub lang: String,
    pub confidence: f64,
    pub margin: f64,
    pub preview: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Classification {
    pub lang: String,
    pub confidence: f64,
    pub margin: f64,
    pub scores: HashMap<String, f64>,
}

struct LangProfile {
    code: &'static str,
    stop_words: &'static [&'static str],
    trigrams: &'static [&'static str],
    endings: &'static [&'static str],
}

const PROFILES: &[LangProfile] = &[
    LangProfile {
        code: "de",
        stop_words: &[
            "der", "die", "das", "und", "nicht", "ist", "ein", "eine", "einer", "eines", "einem",
            "einen", "mit", "auf", "für", "sich", "auch", "wird", "werden", "wurde", "dass",
            "aber", "oder", "über", "nach", "aus", "von", "vom", "dem", "den", "des", "zu", "zum",
            "zur", "im", "am", "um", "bei", "noch", "wie", "nur", "wenn", "als", "sind", "war",
            "waren", "hat", "haben", "hatte", "kann", "können", "muss", "soll", "man", "wir",
            "ihr", "ich", "sie", "er", "es", "dies", "diese", "dieser", "dieses", "sehr", "mehr",
            "schon", "immer", "hier", "dort", "heute", "durch", "gegen", "ohne", "unter", "vor",
            "zwischen", "während", "weil", "obwohl", "jedoch", "denn", "doch", "sondern",
        ],
        trigrams: &[
            "sch", "ich", "ein", "der", "die", "und", "che", "den", "ten", "ung", "gen", "ver",
            "ber", "cht", "ter", "ere", "ach", "aus", "eit", "ste", "nte", "nde", "auf", "ges",
            "lic", "ige", "ern", "das", "mit", "vor", "ben", "ren", "nen", "ist", "ind",
        ],
        endings: &["ung", "keit", "heit", "lich", "isch", "chen", "lein", "schaft", "ieren"],
    },
    LangProfile {
        code: "en",
        stop_words: &[
            "the", "and", "that", "with", "for", "this", "from", "have", "has", "had", "they",
            "their", "them", "would", "could", "should", "which", "about", "into", "there",
            "been", "were", "was", "are", "you", "your", "not", "but", "what", "when", "where",
            "who", "how", "why", "will", "can", "all", "one", "two", "more", "some", "any",
            "only", "also", "very", "just", "than", "then", "now", "here", "out", "our", "its",
            "his", "her", "she", "him", "who", "did", "does", "doing", "done", "between",
            "through", "without", "never", "always", "every", "other", "because", "while",
            "before", "after", "under", "over", "again", "world", "time", "people", "life",
            "nothing", "something", "everything", "however", "therefore", "although", "whether",
        ],
        trigrams: &[
            "the", "and", "ing", "her", "hat", "his", "tha", "ere", "for", "ent", "ion", "ter",
            "was", "you", "ith", "ver", "all", "wit", "thi", "tio", "eve", "oul", "ght", "our",
            "out", "whi", "ave", "hav", "hin", "ome", "rea", "are", "not", "but", "fro", "rom",
        ],
        endings: &["ing", "tion", "ment", "ness", "able", "ible", "ough", "ould", "ight", "ship"],
    },
    LangProfile {
        code: "fr",
        stop_words: &[
            "les", "des", "que", "qui", "une", "dans", "pour", "pas", "sur", "avec", "mais",
            "est", "sont", "nous", "vous", "cette", "tout", "tous", "plus", "comme", "aux", "été",
            "être", "fait", "faire", "ses", "ces", "par", "son", "sa", "leur", "leurs", "elle",
            "elles", "ils", "lui", "dont", "sans", "sous", "entre", "chez", "bien", "très",
            "aussi", "même", "encore", "toujours", "jamais", "rien", "autre", "autres", "peu",
            "temps", "monde", "vie", "homme", "jour", "fois", "peut", "faut", "avoir", "était",
            "avait", "après", "avant", "depuis", "pendant", "alors", "donc", "ainsi", "ceux",
            "celui", "celle", "quelle", "quel", "où", "quand", "pourquoi", "c'est", "d'un",
            "d'une", "l'homme", "n'est", "qu'il", "qu'elle",
        ],
        trigrams: &[
            "ent", "les", "ede", "des", "que", "ait", "ion", "par", "our", "eur", "est", "une",
            "dan", "ans", "pou", "pas", "sur", "ave", "vec", "mai", "ais", "tou", "ous", "com",
            "mme", "qui", "aux", "ell", "lle", "tre", "eau", "eux", "oin", "ain", "ien", "che",
        ],
        endings: &["ment", "tion", "eur", "euse", "aux", "eux", "oir", "ait", "aient", "ique"],
    },
    LangProfile {
        code: "la",
        stop_words: &[
            "est", "et", "non", "in", "ad", "ut", "cum", "sed", "quod", "qui", "quae", "quam",
            "per", "pro", "autem", "enim", "tamen", "inter", "omnes", "omnia", "omnium", "sunt",
            "erat", "erant", "esse", "fuit", "hoc", "haec", "hic", "ille", "illa", "illud",
            "illis", "sine", "sub", "ex", "ab", "si", "ne", "nec", "neque", "vel", "aut", "iam",
            "nunc", "semper", "dum", "ubi", "ibi", "quia", "ita", "ergo", "igitur", "quoque",
            "etiam", "tibi", "mihi", "nobis", "vobis", "meus", "tuus", "suus", "noster", "vester",
            "vita", "pax", "pacem", "bellum", "lex", "ius", "res", "rex", "deus", "dei", "homo",
            "homines", "tempus", "tempora", "mores", "alea", "iacta", "veni", "vidi", "vici",
            "dubio", "reo", "bono", "cogito", "sum", "carpe", "diem", "memento", "mori",
            "errare", "humanum", "mens", "sana", "corpore", "sano", "divide", "impera", "dura",
            "quis", "quid", "cui", "cur", "quot", "tot", "nihil", "nulla", "magna", "magnum",
            "veritas", "scientia", "potentia", "gloria", "mundi", "sic", "transit", "finis",
            "coronat", "opus", "vis", "para", "urbis", "orbis", "populus", "senatus", "roma",
            "patria", "terra", "aqua", "ignis", "animus", "anima", "corpus", "virtus", "fides",
            "spes", "amor", "vincit", "fortuna", "audaces", "iuvat", "ars", "longa", "brevis",
            "acta", "fabula", "plaudite", "vox", "populi", "salus", "suprema", "esto",
        ],
        trigrams: &[
            "que", "ium", "tur", "rum", "bus", "ent", "ant", "unt", "tis", "tus", "ter", "per",
            "pro", "con", "com", "qua", "qui", "quo", "est", "ess", "sse", "ita", "ati", "tio",
            "ion", "one", "nem", "tem", "rem", "sem", "eor", "ori", "ari", "eri", "iri", "mus",
        ],
        endings: &[
            "orum", "arum", "ibus", "tur", "ntur", "mini", "isse", "andi", "endi", "tate", "tatis",
            "ius", "ium", "ae", "um", "em", "is", "us",
        ],
    },
    LangProfile {
        code: "it",
        stop_words: &[
            "che", "non", "per", "una", "con", "della", "delle", "degli", "dello", "sono",
            "anche", "come", "questo", "questa", "questi", "queste", "dalla", "nella", "nelle",
            "nel", "sul", "sulla", "gli", "più", "tutto", "tutti", "tutte", "essere", "stato",
            "stata", "fatto", "tra", "fra", "dopo", "sempre", "molto", "solo", "dove", "quando",
            "perché", "ma", "se", "suo", "sua", "suoi", "loro", "noi", "voi", "lui", "lei",
            "ogni", "altro", "altra", "altri", "senza", "prima", "ancora", "così", "tempo",
            "mondo", "vita", "uomo", "giorno", "bene", "male", "può", "deve", "hanno", "era",
            "erano", "aveva", "quello", "quella", "cui", "chi", "cosa", "niente", "nulla",
        ],
        trigrams: &[
            "che", "ell", "lla", "per", "ion", "one", "ent", "ato", "ata", "tti", "tto", "gli",
            "con", "non", "del", "nel", "sul", "sta", "sto", "ere", "are", "ire", "zio", "nte",
            "ano", "ono", "ino", "ini", "chi", "cch", "ggi", "zz", "qu", "ue", "uo", "ia",
        ],
        endings: &["zione", "mente", "ezza", "ismo", "ista", "abile", "ibile", "avano", "erono"],
    },
    LangProfile {
        code: "es",
        stop_words: &[
            "que", "los", "las", "una", "uno", "un", "el", "por", "con", "para", "como", "pero",
            "más", "del", "este", "esta", "estos", "estas", "son", "está", "están", "sobre",
            "entre", "todo", "todos", "todas", "también", "muy", "desde", "hasta", "cuando",
            "donde", "porque", "sin", "sus", "ese", "esa", "esos", "ser", "fue", "fueron", "era",
            "hay", "tiene", "tienen", "puede", "pueden", "hacer", "hecho", "tiempo", "mundo",
            "vida", "hombre", "día", "siempre", "nunca", "nada", "algo", "otro", "otra", "otros",
            "mismo", "misma", "bien", "solo", "antes", "después", "aquí", "allí", "ahora", "así",
            "quien", "cual", "cuyo", "cuya", "quiero", "lugar", "nombre", "nos", "vos", "ellos",
            "ellas", "usted", "nuestro", "nuestra", "aunque", "sino", "entonces", "luego",
            "mientras", "contra", "hacia", "según",
        ],
        trigrams: &[
            "que", "ent", "ion", "ión", "ado", "ada", "los", "las", "con", "por", "par", "ara",
            "est", "sta", "del", "nde", "nte", "ero", "era", "ido", "ida", "cie", "ien", "uen",
            "cue", "tad", "dad", "men", "com", "omo", "tra", "res", "des", "esp", "aci", "cio",
        ],
        endings: &["ción", "sión", "miento", "mente", "dad", "tad", "able", "ible", "ando", "iendo"],
    },
];

fn extract_words(text: &str) -> Vec<String> {
    let mut words = Vec::new();
    let mut current = String::new();
    for ch in text.chars() {
        if ch.is_alphabetic() || (ch == '\'' && !current.is_empty()) {
            for lc in ch.to_lowercase() {
                current.push(lc);
            }
        } else if !current.is_empty() {
            let trimmed = current.trim_matches('\'').to_string();
            if !trimmed.is_empty() {
                words.push(trimmed);
            }
            current.clear();
        }
    }
    if !current.is_empty() {
        let trimmed = current.trim_matches('\'').to_string();
        if !trimmed.is_empty() {
            words.push(trimmed);
        }
    }
    words
}

/// Klassifiziert ein einzelnes Textsegment in eine der 6 unterstützten Sprachen (`de/en/fr/la/it/es`).
pub fn classify_text(text: &str) -> Classification {
    let words = extract_words(text);
    let mut raw_scores: HashMap<&'static str, f64> = PROFILES.iter().map(|p| (p.code, 0.0)).collect();

    if words.is_empty() {
        let scores = PROFILES.iter().map(|p| (p.code.to_string(), 0.0)).collect();
        return Classification {
            lang: "de".to_string(),
            confidence: 0.0,
            margin: 0.0,
            scores,
        };
    }

    // 1. Diakritika-Signale (sehr trennscharf bei kurzen Zitaten)
    for ch in text.chars() {
        match ch {
            'ä' | 'ö' | 'ü' | 'Ä' | 'Ö' | 'Ü' | 'ß' => {
                *raw_scores.get_mut("de").unwrap() += 3.5;
            }
            'é' | 'è' | 'ê' | 'ë' | 'ç' | 'œ' | 'î' | 'ô' | 'û' | 'É' | 'È' | 'Ê' | 'Ç' => {
                *raw_scores.get_mut("fr").unwrap() += 2.6;
                if matches!(ch, 'è' | 'é' | 'ò' | 'ì' | 'ù') {
                    *raw_scores.get_mut("it").unwrap() += 0.9;
                }
            }
            'à' | 'ò' | 'ì' | 'ù' | 'À' | 'Ò' | 'Ì' | 'Ù' => {
                *raw_scores.get_mut("it").unwrap() += 2.2;
                if matches!(ch, 'à' | 'ù') {
                    *raw_scores.get_mut("fr").unwrap() += 1.6;
                }
            }
            'ñ' | 'Ñ' | '¿' | '¡' => {
                *raw_scores.get_mut("es").unwrap() += 4.5;
            }
            'á' | 'í' | 'ó' | 'ú' | 'Á' | 'Í' | 'Ó' | 'Ú' => {
                *raw_scores.get_mut("es").unwrap() += 2.2;
            }
            _ => {}
        }
    }

    // 2. Funktionswörter, Endungen und Zeichen-Trigramme pro Wort
    for w in &words {
        // Apostroph-Kontraktionen sind typisch für Französisch/Italienisch/Englisch
        if let Some((prefix, _)) = w.split_once('\'') {
            match prefix {
                "l" | "d" | "j" | "qu" | "c" | "n" | "s" | "m" | "t" => {
                    *raw_scores.get_mut("fr").unwrap() += 2.4;
                    if matches!(prefix, "l" | "d" | "un" | "all" | "dell" | "nell") {
                        *raw_scores.get_mut("it").unwrap() += 1.6;
                    }
                }
                "don" | "can" | "won" | "isn" | "aren" | "wasn" | "weren" | "it" | "that"
                | "there" | "i" | "we" | "they" | "you" | "he" | "she" => {
                    *raw_scores.get_mut("en").unwrap() += 2.4;
                }
                _ => {}
            }
        }

        // Charakteristische Buchstabenmuster
        if w.contains('w') || w.contains('k') {
            // Klassisches Latein und Italienisch/Französisch nutzen w/k fast nie
            *raw_scores.get_mut("de").unwrap() += 0.35;
            *raw_scores.get_mut("en").unwrap() += 0.35;
        }
        if w.contains("ae") && !w.contains("ä") {
            *raw_scores.get_mut("la").unwrap() += 0.7;
        }

        let chars: Vec<char> = w.chars().collect();
        let word_trigrams: Vec<String> = if chars.len() >= 3 {
            chars
                .windows(3)
                .map(|win| win.iter().collect::<String>())
                .collect()
        } else {
            Vec::new()
        };

        for profile in PROFILES {
            let entry = raw_scores.get_mut(profile.code).unwrap();
            if profile.stop_words.contains(&w.as_str()) {
                *entry += 3.2;
            }
            if w.len() >= 4 {
                for ending in profile.endings {
                    if w.ends_with(ending) {
                        *entry += 1.1;
                        break;
                    }
                }
            }
            for tg in &word_trigrams {
                if profile.trigrams.contains(&tg.as_str()) {
                    *entry += 0.65;
                }
            }
        }
    }

    // Normalisieren in Wahrscheinlichkeiten (Softmax-ähnlich / linear skaliert für stabile Schwellenwerte)
    let total: f64 = raw_scores.values().copied().sum();
    let mut ranked: Vec<(&'static str, f64)> = raw_scores
        .iter()
        .map(|(&code, &score)| (code, if total > 0.0 { score / total } else { 0.0 }))
        .collect();
    ranked.sort_by(|a, b| {
        b.1.partial_cmp(&a.1)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| a.0.cmp(b.0))
    });

    let (best_lang, best_conf) = ranked[0];
    let second_conf = ranked.get(1).map(|x| x.1).unwrap_or(0.0);
    let margin = (best_conf - second_conf).max(0.0);

    let scores = ranked
        .into_iter()
        .map(|(k, v)| (k.to_string(), (v * 1000.0).round() / 1000.0))
        .collect();

    Classification {
        lang: best_lang.to_string(),
        confidence: (best_conf * 1000.0).round() / 1000.0,
        margin: (margin * 1000.0).round() / 1000.0,
        scores,
    }
}

fn trim_char_span(chars: &[char], mut start: usize, mut end: usize) -> (usize, usize) {
    while start < end && (chars[start].is_whitespace() || chars[start] == '\0') {
        start += 1;
    }
    while end > start && (chars[end - 1].is_whitespace() || chars[end - 1] == '\0') {
        end -= 1;
    }
    (start, end)
}

fn is_already_lang_tagged(chars: &[char], end: usize) -> bool {
    // Prüft ob direkt nach dem Segment `]{lang=...}` oder `{lang=...}` steht
    let slice: String = chars[end..(end + 24).min(chars.len())].iter().collect();
    let trimmed = slice.trim_start();
    trimmed.starts_with("]{lang=")
        || trimmed.starts_with("{lang=")
        || trimmed.starts_with("\"{lang=")
        || trimmed.starts_with("“{lang=")
        || trimmed.starts_with("«{lang=")
}

fn find_quote_spans(chars: &[char]) -> Vec<(usize, usize)> {
    const PAIRS: &[(char, char)] = &[
        ('„', '“'),
        ('“', '”'),
        ('»', '«'),
        ('«', '»'),
        ('"', '"'),
    ];
    let mut spans = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        let ch = chars[i];
        if let Some(&(_, close)) = PAIRS.iter().find(|&&(open, _)| open == ch) {
            // Nicht über Zeilenumbruch oder Maskierung (\0) hinaus suchen
            let mut j = i + 1;
            let mut found = None;
            while j < chars.len() && j - i <= 500 {
                if chars[j] == '\n' || chars[j] == '\0' {
                    break;
                }
                if chars[j] == close {
                    found = Some(j);
                    break;
                }
                j += 1;
            }
            if let Some(close_idx) = found {
                if close_idx > i + 1 {
                    spans.push((i + 1, close_idx));
                }
                i = close_idx + 1;
                continue;
            }
        }
        i += 1;
    }
    spans
}

fn find_sentence_spans(chars: &[char], excluded: &[(usize, usize)]) -> Vec<(usize, usize)> {
    let mut spans = Vec::new();
    let mut seg_start = 0;

    let flush = |start: usize, end: usize, out: &mut Vec<(usize, usize)>| {
        let (s, e) = trim_char_span(chars, start, end);
        if e <= s {
            return;
        }
        // Keine Überlappung mit bereits geprüften Zitaten
        if excluded.iter().any(|&(qs, qe)| s < qe && e > qs) {
            return;
        }
        out.push((s, e));
    };

    let mut i = 0;
    while i < chars.len() {
        let ch = chars[i];
        if ch == '\0' || ch == '\n' {
            flush(seg_start, i, &mut spans);
            seg_start = i + 1;
        } else if matches!(ch, '.' | '!' | '?') {
            let next_is_boundary = i + 1 >= chars.len()
                || chars[i + 1].is_whitespace()
                || matches!(chars[i + 1], '"' | '“' | '”' | '«' | '»' | ')' | ']');
            if next_is_boundary {
                flush(seg_start, i + 1, &mut spans);
                seg_start = i + 1;
            }
        }
        i += 1;
    }
    flush(seg_start, chars.len(), &mut spans);
    spans
}

/// Durchsucht (ggf. mit `\0` maskierten) Djot-Text nach fremdsprachigen Zitaten und Sätzen.
pub fn detect_foreign_spans(
    text: &str,
    default_lang: &str,
    min_words: usize,
    min_chars: usize,
    min_confidence: f64,
) -> Vec<LanguageSpan> {
    let chars: Vec<char> = text.chars().collect();
    let default_norm = default_lang.trim().to_lowercase();
    let mut results = Vec::new();

    let quote_spans = find_quote_spans(&chars);
    let sentence_spans = find_sentence_spans(&chars, &quote_spans);

    // Zitate zuerst prüfen (hier reichen auch kürzere, z. B. 3-Wort-Lateinzitate)
    let mut candidates: Vec<(usize, usize, bool)> = Vec::new();
    for (s, e) in quote_spans {
        candidates.push((s, e, true));
    }
    for (s, e) in sentence_spans {
        candidates.push((s, e, false));
    }
    candidates.sort_by_key(|&(s, _, _)| s);

    for (raw_s, raw_e, is_quote) in candidates {
        let (s, e) = trim_char_span(&chars, raw_s, raw_e);
        if e <= s {
            continue;
        }
        if is_already_lang_tagged(&chars, e) {
            continue;
        }

        let seg_str: String = chars[s..e].iter().collect();
        if seg_str.contains('\0') {
            continue;
        }

        let char_len = e - s;
        let words = extract_words(&seg_str);
        let eff_min_words = if is_quote {
            min_words.max(3)
        } else {
            min_words.max(4)
        };
        let eff_min_chars = if is_quote {
            min_chars.min(14)
        } else {
            min_chars.max(20)
        };

        if words.len() < eff_min_words || char_len < eff_min_chars {
            continue;
        }

        let cls = classify_text(&seg_str);
        if cls.lang == default_norm {
            continue;
        }

        let default_score = cls.scores.get(&default_norm).copied().unwrap_or(0.0);
        let eff_conf = if is_quote {
            (min_confidence - 0.12).max(0.42)
        } else {
            min_confidence.max(0.48)
        };
        let min_margin = if is_quote { 0.14 } else { 0.18 };

        if cls.confidence >= eff_conf
            && cls.margin >= min_margin
            && (cls.confidence - default_score) >= min_margin
        {
            let preview = if seg_str.chars().count() > 90 {
                let head: String = seg_str.chars().take(87).collect();
                format!("{head}…")
            } else {
                seg_str
            };
            results.push(LanguageSpan {
                start: s,
                end: e,
                length: e - s,
                lang: cls.lang,
                confidence: cls.confidence,
                margin: cls.margin,
                preview,
            });
        }
    }

    results
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn classifies_german_english_french_latin() {
        assert_eq!(
            classify_text("Die historische Quelle beschreibt eine wichtige Entwicklung im 18. Jahrhundert.").lang,
            "de"
        );
        assert_eq!(
            classify_text("To be or not to be, that is the question for every writer.").lang,
            "en"
        );
        assert_eq!(
            classify_text("La liberté consiste à pouvoir faire tout ce qui ne nuit pas à autrui.").lang,
            "fr"
        );
        assert_eq!(
            classify_text("Si vis pacem, para bellum — in dubio pro reo.").lang,
            "la"
        );
        assert_eq!(
            classify_text("Nel mezzo del cammin di nostra vita mi ritrovai per una selva oscura.").lang,
            "it"
        );
        assert_eq!(
            classify_text("En un lugar de la Mancha, de cuyo nombre no quiero acordarme.").lang,
            "es"
        );
    }

    #[test]
    fn detects_foreign_quotes_with_exact_unicode_offsets() {
        let text = "Über die römische Taktik hieß es: „Si vis pacem, para bellum.“ Danach folgt deutscher Text.";
        let hits = detect_foreign_spans(text, "de", 3, 14, 0.55);
        assert_eq!(hits.len(), 1, "hits: {hits:?}");
        assert_eq!(hits[0].lang, "la");
        let chars: Vec<char> = text.chars().collect();
        let extracted: String = chars[hits[0].start..hits[0].end].iter().collect();
        assert_eq!(extracted, "Si vis pacem, para bellum.");
    }

    #[test]
    fn skips_already_tagged_and_german_text() {
        let text = "Er zitierte [To be or not to be, that is the question]{lang=en} und schrieb ruhig weiter auf Deutsch.";
        let hits = detect_foreign_spans(text, "de", 3, 14, 0.55);
        assert!(hits.is_empty(), "erwartet keine Treffer, bekommen: {hits:?}");
    }
}
