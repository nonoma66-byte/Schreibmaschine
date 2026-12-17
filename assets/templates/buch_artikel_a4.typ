// =============================================================================
// SchreibmaschinePY — Schlichte DIN-A4-Artikel-Vorlage (KOMA scrartcl-Stil)
// Ablage: assets/templates/buch_artikel_a4.typ
//
// Ohne Titelei-Ballast und ohne erzwungene Seitenumbrüche vor Überschriften.
// Ideal für Aufsätze, Handbücher, Protokolle, Gutachten und Alltagstexte.
// Alle Optionen lassen sich direkt über --input (Export-Dialog / D3-Rückkanal)
// oder bequem hier im Kopfbereich anpassen.
//
// @param font_family       | choice(serif,sans,cmr) | Schriftfamilie | default=serif | group=Typografie
// @param heading_font      | choice(match,sans,serif) | Überschriften-Schrift | default=match | group=Typografie
// @param par_style         | choice(halfskip,indent) | Absatzstil | default=halfskip | group=Typografie
// @param justify           | bool | Blocksatz | default=true | group=Typografie
// @param heading_numbering | choice(none,1.1) | Kapitelnummerierung | default=none | group=Struktur
// @param header_mode       | choice(none,title,section,custom) | Kopfzeile | default=none | group=Kopf- & Fußzeile
// @param header_text       | str | Eigener Kopfzeilentext | default= | meta=titel,title | group=Kopf- & Fußzeile | hint=Wird angezeigt, wenn Kopfzeile auf „custom“ steht.
// @param header_rule       | bool | Trennlinie unter Kopfzeile | default=true | group=Kopf- & Fußzeile
// @param page_num_pos      | choice(bottom-center,bottom-right,top-right,none) | Seitenzahl-Position | default=bottom-center | group=Kopf- & Fußzeile
// @param page_num_style    | choice(1,of) | Seitenzahl-Stil | default=1 | group=Kopf- & Fußzeile
// @param page_num_first    | bool | Seitenzahl auf Seite 1 | default=true | group=Kopf- & Fußzeile
// @param start_page        | int(1..9999) | Startseitenzahl | default=1 | group=Kopf- & Fußzeile | hint=Erste Seitenzahl des Artikels (z. B. für Sammelband-Beiträge).
// @param margin_top        | float(8..45) | Rand oben (mm) | default=25 | group=Seitenränder
// @param margin_bottom     | float(8..45) | Rand unten (mm) | default=25 | group=Seitenränder
// @param frame_images      | bool | Bilder fein rahmen (0,4 pt) | default=true | group=Typografie
// =============================================================================

#import "table_style.typ": apply-table-style
#show: apply-table-style
#import "image_style.typ": apply-image-style
#show: doc => apply-image-style(doc, default_frame: true)

// --- 1. Basis-Parameter (Export-Dialog + Artikel-Defaults, defensiv geparst) ---
#let _in_int(key, fallback) = {
  let raw = sys.inputs.at(key, default: "").trim()
  if raw == "" { fallback } else { int(raw) }
}
#let _in_float(key, fallback) = {
  let raw = sys.inputs.at(key, default: "").trim()
  if raw == "" { fallback } else { float(raw) }
}

#let paper_key = sys.inputs.at("paper", default: "a4")
#let col_count = calc.max(1, _in_int("columns", 1))
#let font_size = _in_float("font_size", 11.0) * 1pt
#let doc_lang = sys.inputs.at("lang", default: "de")

// Seitenränder (Standard: klassische 25 mm rundum auf DIN A4)
#let margin_inside = _in_float("margin_inside", 25.0) * 1mm
#let margin_outside = _in_float("margin_outside", 25.0) * 1mm
#let margin_top = _in_float("margin_top", 25.0) * 1mm
#let margin_bottom = _in_float("margin_bottom", 25.0) * 1mm
#let bleed_mm = _in_float("bleed_mm", 0.0) * 1mm
#let use_cmyk_black = sys.inputs.at("cmyk_black", default: "false") == "true"

// Dokument-Metadaten (optionaler kompakter Kopfbereich oben auf Seite 1)
#let doc_title = sys.inputs.at("title", default: "")
#let doc_subtitle = sys.inputs.at("subtitle", default: "")
#let doc_author = sys.inputs.at("author", default: "")
#let doc_imprint = sys.inputs.at("imprint", default: "")
#let show_header_block = sys.inputs.at("frontmatter", default: "false") == "true"
#let show_toc = sys.inputs.at("toc", default: "false") == "true"
#let toc_depth = calc.max(1, calc.min(6, _in_int("toc_depth", 2)))

// Typografie- & Layout-Stellschrauben (Artikel-Stil)
#let font_family = sys.inputs.at("font_family", default: "serif")
#let heading_font = sys.inputs.at("heading_font", default: "match")
#let par_style = sys.inputs.at("par_style", default: "halfskip")
#let use_justify = sys.inputs.at("justify", default: "true") == "true"
#let heading_numbering = sys.inputs.at("heading_numbering", default: "none")

// Kopfzeile & Seitenzahl
#let header_mode = sys.inputs.at("header_mode", default: "none")
#let header_text = sys.inputs.at("header_text", default: "")
#let header_rule = sys.inputs.at("header_rule", default: "true") == "true"
#let page_num_pos = sys.inputs.at("page_num_pos", default: "bottom-center")
#let page_num_style = sys.inputs.at("page_num_style", default: "1")
#let page_num_first = sys.inputs.at("page_num_first", default: "true") == "true"
#let start_page = calc.max(1, _in_int("start_page", 1))

// Anmerkungs-Modus: "footnotes" | "end_before_refs" | "end_after_refs" | "chapter"
#let notes_mode = sys.inputs.at("notes_mode", default: "footnotes")
#let use_endnotes = notes_mode != "footnotes"
#let endnotes_links = sys.inputs.at("endnotes_links", default: "true") == "true"
#let endnotes_title = sys.inputs.at("endnotes_title", default: "")
#let endnotes_state = state("art_endnotes", (next: 1, items: ()))

// --- 2. Schriftfamilien & Seitenformat ---
#let body_fonts = if font_family == "sans" {
  ("Libertinus Sans", "Calibri", "Arial", "Segoe UI Symbol")
} else if font_family == "cmr" {
  ("New Computer Modern", "Libertinus Serif", "Georgia", "Segoe UI Symbol")
} else {
  ("Libertinus Serif", "Georgia", "Times New Roman", "Segoe UI Symbol")
}

#let head_fonts = if heading_font == "sans" {
  ("Libertinus Sans", "Calibri", "Arial", "Segoe UI Symbol")
} else if heading_font == "serif" {
  ("Libertinus Serif", "Georgia", "Times New Roman", "Segoe UI Symbol")
} else {
  body_fonts
}

#let page_dims = if paper_key == "a5" {
  (148mm, 210mm)
} else if paper_key == "taschenbuch" {
  (135mm, 215mm)
} else if paper_key == "jahrbuch" {
  (170mm, 240mm)
} else {
  (210mm, 297mm)
}

#let page_setup = if bleed_mm > 0mm {
  (width: page_dims.at(0) + 2 * bleed_mm, height: page_dims.at(1) + 2 * bleed_mm)
} else if paper_key == "a5" {
  (paper: "a5")
} else if paper_key == "taschenbuch" or paper_key == "jahrbuch" {
  (width: page_dims.at(0), height: page_dims.at(1))
} else {
  (paper: "a4")
}

// Hilfsfunktion: Seitenzahl formatieren
#let _format_pnum(p, total) = {
  if page_num_style == "of" {
    if doc_lang == "de" [Seite #p von #total] else [Page #p of #total]
  } else {
    [#p]
  }
}

// --- 3. Seite, Kopf- & Fußzeile ---
#set page(
  ..page_setup,
  columns: col_count,
  margin: (
    inside: margin_inside + bleed_mm,
    outside: margin_outside + bleed_mm,
    top: margin_top + bleed_mm,
    bottom: margin_bottom + bleed_mm,
  ),
  header-ascent: 35%,
  footer-descent: 35%,
  header: context {
    let phys_p = here().page()
    let p = counter(page).get().first()
    let total = counter(page).final().first()
    let show_pnum = page_num_pos == "top-right" and (phys_p > 1 or page_num_first)

    let left_txt = if phys_p == 1 or header_mode == "none" {
      ""
    } else if header_mode == "custom" {
      header_text
    } else if header_mode == "title" {
      doc_title
    } else if header_mode == "section" {
      let prev_h = query(selector(heading.where(level: 1)).before(here()))
      if prev_h.len() > 0 { prev_h.last().body } else { doc_title }
    } else {
      ""
    }

    if left_txt != "" or show_pnum {
      set text(size: 8.5pt, fill: luma(90))
      grid(
        columns: (1fr, auto),
        align: (left + bottom, right + bottom),
        [#left_txt],
        if show_pnum [#_format_pnum(p, total)] else [],
      )
      if header_rule and left_txt != "" {
        v(-0.65em)
        line(length: 100%, stroke: 0.4pt + luma(180))
      }
    }
  },
  footer: context {
    let phys_p = here().page()
    let p = counter(page).get().first()
    let total = counter(page).final().first()
    if phys_p == 1 and not page_num_first {
      none
    } else if page_num_pos == "bottom-center" {
      align(center, text(size: 9.5pt, fill: luma(70), _format_pnum(p, total)))
    } else if page_num_pos == "bottom-right" {
      align(right, text(size: 9.5pt, fill: luma(70), _format_pnum(p, total)))
    } else {
      none
    }
  },
)

#if start_page > 1 {
  counter(page).update(start_page)
}

// --- 4. Grundtypografie & Absatzstil ---
#set text(
  font: body_fonts,
  size: font_size,
  fill: if use_cmyk_black { cmyk(0%, 0%, 0%, 100%) } else { luma(20) },
  lang: doc_lang,
  region: if doc_lang == "de" { "DE" } else { auto },
  hyphenate: true,
  costs: (
    widow: 100%,
    orphan: 100%,
  ),
)

// Verhindert TeX-Ligaturen (!‘ -> ¡ und ?‘ -> ¿) in New Computer Modern u. a.
#show "!": it => it + sym.wj
#show "?": it => it + sym.wj

// Kursiv-Ausgleich nach schließenden Anführungszeichen (verhindert Kollision mit Fußnotenziffern)
#show emph: it => {
  show regex("[“”‘’»«]"): q => q + sym.wj + box(width: 0.13em)
  it
}

#set par(
  justify: use_justify,
  leading: 0.65em,
  spacing: if par_style == "indent" { 0.65em } else { 1.05em },
  first-line-indent: if par_style == "indent" { 1.2em } else { 0pt },
)

// --- 5. Fußnoten (umbrechbar mit hängendem Einzug) & Endnoten ---
#let render_endnotes(as_chapter_end: false) = {
  context {
    let items = endnotes_state.get().items
    if items.len() > 0 {
      let heading_title = if endnotes_title != "" {
        endnotes_title
      } else if doc_lang == "de" {
        "Anmerkungen"
      } else {
        "Endnotes"
      }
      if as_chapter_end {
        v(1.2em)
        line(length: 30%, stroke: 0.4pt + luma(150))
        v(0.4em)
        text(font: head_fonts, size: 1.05em, weight: "bold", heading_title)
        v(0.45em)
      } else {
        v(1.4em)
        heading(level: 1, outlined: true, numbering: none, heading_title)
      }
      set text(size: 0.85em)
      set par(justify: use_justify, leading: 0.55em, spacing: 0.45em, first-line-indent: 0pt)
      for (num, body) in items {
        let num_cell = if endnotes_links {
          [#link(label("en-ref-" + str(num)))[#num]#metadata(num)#label("en-body-" + str(num))]
        } else {
          [#num]
        }
        block(
          width: 100%,
          breakable: true,
          above: 0pt,
          below: 0.4em,
          inset: (left: 2.0em),
          place(top + left, dx: -2.0em)[#num_cell] + body,
        )
      }
    }
  }
  endnotes_state.update(st => (next: st.next, items: ()))
}

#set footnote.entry(
  indent: 0pt,
  gap: if use_endnotes { 0pt } else { 0.45em },
  clearance: if use_endnotes { 0pt } else { 0.9em },
  separator: if use_endnotes { none } else { line(length: 32%, stroke: 0.4pt + luma(120)) },
)

#show footnote.entry: it => if use_endnotes {
  none
} else {
  context {
    let loc = it.note.location()
    let num = numbering(it.note.numbering, ..counter(footnote).at(loc))
    set text(size: 0.85em)
    set par(justify: use_justify, leading: 0.52em, spacing: 0.4em, first-line-indent: 0pt)
    block(
      width: 100%,
      breakable: true,
      above: 0pt,
      below: 0pt,
      inset: (left: 2.0em),
      place(top + left, dx: -2.0em)[#num] + it.note.body,
    )
  }
}

#show footnote: it => if use_endnotes {
  endnotes_state.update(st => (
    next: st.next + 1,
    items: st.items + ((st.next, it.body),),
  ))
  context {
    let n = endnotes_state.get().next - 1
    sym.wj + box(width: 0.10em) + sym.wj
    if endnotes_links {
      [#link(label("en-body-" + str(n)))[#text(style: "normal", super[#n])]#metadata(n)#label("en-ref-" + str(n))]
    } else {
      text(style: "normal", super[#n])
    }
  }
} else {
  sym.wj + box(width: 0.10em) + sym.wj + text(style: "normal", it)
}

// Querverweise auf Fußnoten-Labels (z. B. "wie Anm. 3")
#show ref: it => {
  let el = it.element
  if el != none and el.func() not in (heading, figure, math.equation, footnote) {
    context counter(footnote).at(it.target).first()
  } else {
    it
  }
}

#show metadata.where(value: "ENDNOTES_HERE"): _ => {
  if notes_mode == "end_before_refs" {
    render_endnotes(as_chapter_end: false)
  } else if notes_mode == "chapter" {
    render_endnotes(as_chapter_end: true)
  }
}

// --- 6. Überschriften (im Textfluss, KEIN erzwungener Seitenumbruch) ---
#set heading(numbering: if heading_numbering == "none" { none } else { heading_numbering })

#show heading: set text(font: head_fonts, weight: "bold", fill: luma(15))
#show heading: set par(first-line-indent: 0pt, justify: false)
#show heading: set block(sticky: true)

#show heading.where(level: 1): set text(size: 1.42em)
#show heading.where(level: 1): set block(above: 1.6em, below: 0.75em)
#show heading.where(level: 1): it => {
  if notes_mode == "chapter" {
    render_endnotes(as_chapter_end: true)
  }
  it
}

#show heading.where(level: 2): set text(size: 1.18em)
#show heading.where(level: 2): set block(above: 1.35em, below: 0.55em)

#show heading.where(level: 3): set text(size: 1.04em)
#show heading.where(level: 3): set block(above: 1.05em, below: 0.4em)

// --- 7. Zitate, Codeblöcke & Abbildungen ---
#show quote.where(block: true): it => {
  block(
    width: 100%,
    above: 0.8em,
    below: 0.8em,
    inset: (left: 1.1em, right: 0.6em, y: 0.2em),
    stroke: (left: 1.5pt + luma(200)),
    text(style: "italic", fill: luma(45), it),
  )
}

#show raw.where(block: true): it => {
  block(
    width: 100%,
    fill: luma(247),
    stroke: 0.4pt + luma(220),
    inset: 8pt,
    radius: 2pt,
    text(size: 0.88em, it),
  )
}

#show figure.caption: it => {
  set text(size: 0.88em, fill: luma(70))
  set par(first-line-indent: 0pt, justify: false)
  it
}

// --- 8. Optionaler kompakter Artikel-Kopf (Seite 1, kein eigenes Deckblatt) ---
#if show_header_block and doc_title != "" {
  block(width: 100%, below: 1.4em, sticky: true)[
    #set par(first-line-indent: 0pt, justify: false)
    #text(font: head_fonts, size: 1.75em, weight: "bold", fill: luma(15), doc_title)
    #if doc_subtitle != "" [
      #v(0.25em)
      #text(size: 1.1em, style: "italic", fill: luma(75), doc_subtitle)
    ]
    #if doc_author != "" or doc_imprint != "" [
      #v(0.55em)
      #text(size: 0.95em, fill: luma(75))[
        #doc_author#if doc_author != "" and doc_imprint != "" [ · ]#doc_imprint.replace("\\", " · ")
      ]
    ]
    #v(0.5em)
    #line(length: 100%, stroke: 0.5pt + luma(180))
  ]
}

// --- 9. Optionales kompaktes Inhaltsverzeichnis (im Fluss, ohne Zwangs-Umbruch) ---
#if show_toc {
  outline(
    depth: toc_depth,
    indent: auto,
    title: if doc_lang == "de" { "Inhalt" } else { "Contents" },
  )
  v(1.2em)
}

// --- 10. Manuskript-Inhalt aus SchreibmaschinePY (Pandoc -> content.typ) ---
#include "content.typ"

// Restliche Endnoten ausgeben
#if use_endnotes {
  render_endnotes(as_chapter_end: notes_mode == "chapter")
}
