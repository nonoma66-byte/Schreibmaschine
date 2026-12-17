// SchreibmaschinePY — Parametrisierbare Buchdruck-Vorlage (Typst)
// Ablage: assets/templates/buch_druck.typ
// Alle Werte lassen sich über den Export-Dialog (--input) oder direkt hier anpassen.

#let paper_key = sys.inputs.at("paper", default: "a5")
#let col_count = int(sys.inputs.at("columns", default: "1"))
#let font_size = float(sys.inputs.at("font_size", default: "10.5")) * 1pt
#let margin_inside = float(sys.inputs.at("margin_inside", default: "20")) * 1mm
#let margin_outside = float(sys.inputs.at("margin_outside", default: "16")) * 1mm
#let margin_top = float(sys.inputs.at("margin_top", default: "18")) * 1mm
#let margin_bottom = float(sys.inputs.at("margin_bottom", default: "20")) * 1mm
#let bleed_mm = float(sys.inputs.at("bleed_mm", default: "0")) * 1mm
#let use_cmyk_black = sys.inputs.at("cmyk_black", default: "false") == "true"
#let doc_lang = sys.inputs.at("lang", default: "de")
#let book_title = sys.inputs.at("title", default: "")
#let book_subtitle = sys.inputs.at("subtitle", default: "")
#let book_author = sys.inputs.at("author", default: "")
#let book_imprint = sys.inputs.at("imprint", default: "")
#let show_frontmatter = sys.inputs.at("frontmatter", default: "true") == "true"
#let show_toc = sys.inputs.at("toc", default: "false") == "true"
#let toc_depth = int(sys.inputs.at("toc_depth", default: "2"))

// Anmerkungs-Modus: "footnotes" | "end_before_refs" | "end_after_refs" | "chapter"
#let notes_mode = sys.inputs.at("notes_mode", default: "footnotes")
#let use_endnotes = notes_mode != "footnotes"
#let endnotes_links = sys.inputs.at("endnotes_links", default: "true") == "true"
#let endnotes_title = sys.inputs.at("endnotes_title", default: "")

#let endnotes_state = state("endnotes", (next: 1, items: ()))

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
        v(1.4em)
        line(length: 30%, stroke: 0.5pt + luma(140))
        v(0.5em)
        text(size: 1.1em, weight: "bold", heading_title)
        v(0.5em)
      } else {
        pagebreak(weak: true)
        v(1.6em)
        heading(level: 1, outlined: true, heading_title)
      }
      set text(size: 0.85em)
      set par(justify: true, leading: 0.55em, first-line-indent: 0pt)
      for (num, body) in items {
        let num_cell = if endnotes_links {
          [#link(label("en-ref-" + str(num)))[#num]#metadata(num)#label("en-body-" + str(num))]
        } else {
          [#num]
        }
        grid(
          columns: (2.0em, 1fr),
          column-gutter: 0pt,
          align: (left + top, left + top),
          num_cell,
          body,
        )
        v(0.45em)
      }
    }
  }
  endnotes_state.update(st => (next: st.next, items: ()))
}

#import "table_style.typ": apply-table-style
#show: apply-table-style
#import "image_style.typ": apply-image-style
#show: doc => apply-image-style(doc, default_frame: true)

#let page_dims = if paper_key == "taschenbuch" {
  (135mm, 215mm)
} else if paper_key == "jahrbuch" {
  (170mm, 240mm)
} else if paper_key == "a4" {
  (210mm, 297mm)
} else {
  (148mm, 210mm)
}

#let page_setup = if bleed_mm > 0mm {
  (width: page_dims.at(0) + 2 * bleed_mm, height: page_dims.at(1) + 2 * bleed_mm)
} else if paper_key == "a4" {
  (paper: "a4")
} else if paper_key == "taschenbuch" or paper_key == "jahrbuch" {
  (width: page_dims.at(0), height: page_dims.at(1))
} else {
  (paper: "a5")
}

#set page(
  ..page_setup,
  margin: (
    inside: margin_inside + bleed_mm,
    outside: margin_outside + bleed_mm,
    top: margin_top + bleed_mm,
    bottom: margin_bottom + bleed_mm,
  ),
  numbering: "1",
  number-align: bottom + center,
)

#set text(
  font: ("Libertinus Serif", "Georgia", "Times New Roman", "Segoe UI Symbol"),
  size: font_size,
  fill: if use_cmyk_black { cmyk(0%, 0%, 0%, 100%) } else { black },
  lang: doc_lang,
  hyphenate: true,
  costs: (
    widow: 100%,
    orphan: 100%,
  ),
)

// Verhindert TeX-Ligaturen (!‘ -> ¡ und ?‘ -> ¿) in TeX-Schriften
#show "!": it => it + sym.wj
#show "?": it => it + sym.wj

// Kursiv-Ausgleich nach schließenden Anführungszeichen (verhindert Kollision mit Fußnotenziffern)
#show emph: it => {
  show regex("[“”‘’»«]"): q => q + sym.wj + box(width: 0.13em)
  it
}

#set par(
  justify: true,
  leading: 0.68em,
  spacing: 0.68em,
  first-line-indent: 1.2em,
)

// Fußnoten-Layout ODER Endnoten-Sammler (unterdrückt Fußnoten unten auf der Seite komplett)
#set footnote.entry(
  indent: 0pt,
  gap: if use_endnotes { 0pt } else { 0.55em },
  clearance: if use_endnotes { 0pt } else { 1em },
  separator: if use_endnotes { none } else { line(length: 30%, stroke: 0.5pt + luma(100)) },
)

// Querverweise auf Fußnoten-Labels (z. B. "wie Anm. 3" aus LaTeX \label/\ref)
#show ref: it => {
  let el = it.element
  if el != none and el.func() not in (heading, figure, math.equation, footnote) {
    context counter(footnote).at(it.target).first()
  } else {
    it
  }
}

#show footnote.entry: it => if use_endnotes {
  none
} else {
  context {
    let loc = it.note.location()
    let num = numbering(
      it.note.numbering,
      ..counter(footnote).at(loc),
    )
    set text(size: 0.85em)
    set par(justify: true, leading: 0.55em, first-line-indent: 0pt)
    grid(
      columns: (2.0em, 1fr),
      column-gutter: 0pt,
      align: (left + top, left + top),
      [#num],
      it.note.body,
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

// Platzhalter-Hook (wird vom Exporter direkt vor das Literaturverzeichnis gesetzt)
#show metadata.where(value: "ENDNOTES_HERE"): _ => {
  if notes_mode == "end_before_refs" {
    render_endnotes(as_chapter_end: false)
  } else if notes_mode == "chapter" {
    render_endnotes(as_chapter_end: true)
  }
}

// Überschriften sauber gliedern (sticky am Folgeabsatz; bei kapitelweisen Endnoten erst Kapitel abschließen)
#show heading: set align(left)
#show heading: set text(weight: "bold")
#show heading: set par(first-line-indent: 0pt, justify: false)
#show heading: set block(sticky: true)

#show heading.where(level: 1): set text(size: 1.45em)
#show heading.where(level: 1): set block(above: 1.6em, below: 0.8em)
#show heading.where(level: 1): it => {
  if notes_mode == "chapter" {
    render_endnotes(as_chapter_end: true)
  }
  pagebreak(weak: true)
  it
}

#show heading.where(level: 2): set text(size: 1.2em)
#show heading.where(level: 2): set block(above: 1.2em, below: 0.65em)

#show heading.where(level: 3): set text(size: 1.05em)
#show heading.where(level: 3): set block(above: 0.9em, below: 0.45em)

// Zitate, Codeblöcke & Bildunterschriften ruhig gestalten
#show quote.where(block: true): it => {
  pad(left: 1.2em, right: 0.8em, top: 0.4em, bottom: 0.4em, text(style: "italic", it))
}

#show raw.where(block: true): it => {
  block(
    width: 100%,
    fill: luma(246),
    inset: 8pt,
    radius: 3pt,
    text(size: 0.88em, it),
  )
}

#show figure.caption: it => {
  set text(size: 0.88em, fill: luma(60))
  set par(first-line-indent: 0pt, justify: false)
  it
}

// Hilfsfunktion für manuelle Zeilenumbrüche per "\" (z. B. "Köthen\2026" oder lange Titel)
#let _zeilen(txt) = txt.split("\\").map(s => s.trim()).join(linebreak())

// Optionales Titelblatt (gesteuert über "Mit Vorspann / Titelei" im Export-Dialog)
#if show_frontmatter and book_title != "" {
  set page(numbering: none)
  set par(first-line-indent: 0pt, justify: false)
  v(24%)
  align(center)[
    #if book_author != "" [
      #text(size: 1.15em, tracking: 0.08em)[#_zeilen(book_author)]
      #v(0.9em)
    ]
    #text(size: 2.0em, weight: "bold")[#_zeilen(book_title)]
    #if book_subtitle != "" [
      #v(0.55em)
      #text(size: 1.2em, style: "italic", fill: luma(60))[#_zeilen(book_subtitle)]
    ]
  ]
  if book_imprint != "" {
    v(1fr)
    align(center)[
      #text(size: 1.0em, tracking: 0.04em)[#_zeilen(book_imprint)]
    ]
    v(6mm)
  }
  pagebreak()
  counter(page).update(1)
}

// Optionales Inhaltsverzeichnis (mit wählbarer Tiefe)
#if show_toc {
  outline(
    depth: toc_depth,
    indent: auto,
    title: if doc_lang == "de" { "Inhalt" } else { "Contents" },
  )
  pagebreak()
}

// Eigentlicher Manuskript-Inhalt (aus Pandoc-Djot konvertiert)
#set columns(col_count, gutter: 6mm)
#include "content.typ"

// Restliche Endnoten ausgeben (für "end_after_refs", letztes Kapitel oder falls kein Literaturverzeichnis existiert)
#if use_endnotes {
  render_endnotes(as_chapter_end: notes_mode == "chapter")
}
