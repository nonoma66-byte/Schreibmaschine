// =============================================================================
// SchreibmaschinePY — Universelle Jahrbuch- & Sammelband-Vorlage (Typst)
// Ablage: assets/templates/buch_jahrbuch.typ
// Vollständig parametrisiert über Export-Dialog & plugins/jahrbuch.py (projekt.yaml)
// =============================================================================

#import "table_style.typ": apply-table-style
#import "image_style.typ": apply-image-style, no-frame
#show: doc => apply-image-style(doc, default_frame: true)
#import "jahrbuch_bausteine.typ": *

// --- Basis- & Reihen-Metadaten (alle neutral vorbelegt) ---
#let paper_key = sys.inputs.at("paper", default: "jahrbuch")
#let col_count = int(sys.inputs.at("columns", default: "1"))
#let font_size = float(sys.inputs.at("font_size", default: "10")) * 1pt
#let doc_lang = sys.inputs.at("lang", default: "de")

#let series_title = sys.inputs.at("series_title", default: sys.inputs.at("title", default: "Jahrbuch"))
#let book_subtitle = sys.inputs.at("subtitle", default: "")
#let band_nr = sys.inputs.at("volume", default: sys.inputs.at("band", default: ""))
#let band_jahr = sys.inputs.at("year", default: sys.inputs.at("jahr", default: ""))
#let book_editor = sys.inputs.at("editor", default: sys.inputs.at("author", default: ""))
#let book_imprint = sys.inputs.at("imprint", default: "")
#let publisher_info = sys.inputs.at("publisher_info", default: "")
#let band_issn = sys.inputs.at("issn", default: "")
#let band_isbn = sys.inputs.at("isbn", default: "")
#let signet_pfad = sys.inputs.at("signet", default: "")

#let show_frontmatter = sys.inputs.at("frontmatter", default: "false") == "true"
#let show_toc = sys.inputs.at("toc", default: "false") == "true"
#let footnote_relax = sys.inputs.at("footnote_relax", default: "true") == "true"

// --- Seitengröße & Satzspiegel (klassisch 170x240, KOMA-DIV oder manuell) ---
#let page_dims = if paper_key == "a5" {
  (148mm, 210mm)
} else if paper_key == "taschenbuch" {
  (135mm, 215mm)
} else if paper_key == "a4" {
  (210mm, 297mm)
} else {
  // Standard-Jahrbuchformat
  (170mm, 240mm)
}
#let page_w = page_dims.at(0)
#let page_h = page_dims.at(1)
#let bleed_mm = float(sys.inputs.at("bleed_mm", default: "0")) * 1mm

#let margin_mode = sys.inputs.at("margin_mode", default: "auto")
#let div_val = float(sys.inputs.at("div", default: "10"))
#let bcor_val = float(sys.inputs.at("bcor", default: "4")) * 1mm

#let margin_in_manual = float(sys.inputs.at("margin_inside", default: "23")) * 1mm
#let margin_out_manual = float(sys.inputs.at("margin_outside", default: "30")) * 1mm
#let margin_top_manual = float(sys.inputs.at("margin_top", default: "20")) * 1mm
#let margin_bot_manual = float(sys.inputs.at("margin_bottom", default: "34")) * 1mm

#let page_margins = if margin_mode == "manual" {
  (
    inside: margin_in_manual,
    outside: margin_out_manual,
    top: margin_top_manual,
    bottom: margin_bot_manual,
  )
} else if margin_mode == "auto" and paper_key == "jahrbuch" {
  // Bewährter klassischer Jahrbuch-Satzspiegel für 170 x 240 mm
  (
    inside: 23mm,
    outside: 30mm,
    top: 20mm,
    bottom: 34mm,
  )
} else {
  // Harmonische KOMA-DIV-Berechnung für A5, Taschenbuch, A4 oder explizites margin_mode="div"
  satzspiegel(page_w, page_h, div: div_val, bcor: bcor_val)
}

#show: apply-table-style

// -----------------------------------------------------------------------------
// 1. Seite, Schrift, Blocksatz & Schusterjungen-/Hurenkinder-Schutz
// -----------------------------------------------------------------------------
#let final_margins = if bleed_mm > 0mm {
  (
    inside: page_margins.inside + bleed_mm,
    outside: page_margins.outside + bleed_mm,
    top: page_margins.top + bleed_mm,
    bottom: page_margins.bottom + bleed_mm,
  )
} else {
  page_margins
}

#set page(
  width: page_w + 2 * bleed_mm,
  height: page_h + 2 * bleed_mm,
  columns: col_count,
  margin: final_margins,
  footer-descent: 35%,
  footer: context {
    let phys = here().page()
    let p = counter(page).get().first()
    let befores = query(<jb-before-rechts>)
    let afters = query(<jb-after-rechts>)
    let is_blank = false
    for i in range(calc.min(befores.len(), afters.len())) {
      let b = befores.at(i).location().page()
      let a = afters.at(i).location().page()
      if b < phys and phys < a {
        is_blank = true
      }
    }
    if is_blank or (show_frontmatter and phys <= 4) {
      none
    } else {
      align(center, text(size: font_size, fill: cmyk_black)[#p])
    }
  },
)

#set text(
  font: ("New Computer Modern", "Libertinus Serif", "Georgia", "Segoe UI Symbol"),
  size: font_size,
  fill: cmyk_black,
  lang: doc_lang,
  region: if doc_lang == "de" { "DE" } else { auto },
  hyphenate: true,
  costs: (
    widow: 100%,
    orphan: 100%,
    hyphenation: 100%,
  ),
)

// Verhindert TeX-Ligaturen (!‘ -> ¡ und ?‘ -> ¿) in New Computer Modern u. a.
#show "!": it => it + sym.wj
#show "?": it => it + sym.wj

// Kursiv-Ausgleich nach schließenden Anführungszeichen & nicht-umbruchfähiger Haarspalt vor Fußnoten
#show emph: it => {
  show regex("[“”‘’»«]"): q => q + sym.wj + box(width: 0.13em)
  it
}
#show footnote: it => sym.wj + box(width: 0.10em) + sym.wj + text(style: "normal", it)

// Klassischer Buchsatz: kein zusätzlicher Leerraum zwischen Absätzen (spacing == leading)
#set par(
  justify: true,
  leading: 0.62em,
  spacing: 0.62em,
  first-line-indent: 1.2em,
)

#set block(spacing: 0.62em)

// -----------------------------------------------------------------------------
// 2. Fußnoten (umbrechbar mit hängendem Einzug + Querverweise auf Anm.-Labels)
// -----------------------------------------------------------------------------
#set footnote.entry(
  indent: 0pt,
  gap: 0.45em,
  separator: line(length: 35%, stroke: 0.4pt + cmyk_black),
)

#show footnote.entry: it => context {
  let loc = it.note.location()
  let num = numbering(it.note.numbering, ..counter(footnote).at(loc))
  set text(
    size: 8.2pt,
    fill: cmyk_black,
    costs: if footnote_relax { (widow: 0%, orphan: 0%) } else { (widow: 100%, orphan: 100%) },
  )
  set par(
    justify: true,
    leading: 0.52em,
    spacing: 0.45em,
    first-line-indent: 0pt,
  )
  block(
    width: 100%,
    breakable: true,
    above: 0pt,
    below: 0pt,
    inset: (left: 2.0em),
    place(top + left, dx: -2.0em)[#num] + it.note.body,
  )
}

// Querverweise auf Fußnoten-Labels (z. B. "wie Anm. 3" aus LaTeX \label/\ref -> @fn:...)
#show ref: it => {
  let el = it.element
  if el != none and el.func() not in (heading, figure, math.equation, footnote) {
    context counter(footnote).at(it.target).first()
  } else {
    it
  }
}

// -----------------------------------------------------------------------------
// 3. Überschriften (zentriert, fett – Ebene 1 immer rechts, erster Absatz uneingerückt)
// -----------------------------------------------------------------------------
#show heading: set align(center)
#show heading: set text(weight: "bold", fill: cmyk_black)
#show heading: set par(first-line-indent: 0pt, justify: false)
#show heading: set block(sticky: true)

#show heading.where(level: 1): set text(size: 14pt)
#show heading.where(level: 1): set block(above: 1.6em, below: 1.05em)
#show heading.where(level: 1): it => {
  start_rechts()
  it
}

#show heading.where(level: 2): set text(size: 12pt)
#show heading.where(level: 2): set block(above: 1.4em, below: 0.85em)

#show heading.where(level: 3): set text(size: 10pt)
#show heading.where(level: 3): set block(above: 1.4em, below: 0.85em)

// -----------------------------------------------------------------------------
// 4. Abbildungen & Tabellen (0.4pt-Rahmen, kursive Abb.-Unterschrift)
// -----------------------------------------------------------------------------
#set figure(numbering: "1")
#show figure.where(kind: image): set figure(supplement: [Abb.])
#show figure.where(kind: table): set figure(supplement: [Tabelle])
#show figure.where(kind: table): set figure.caption(position: bottom)

#show figure.caption: it => {
  set text(size: 8.2pt, style: "italic", fill: cmyk_black)
  set par(justify: false, first-line-indent: 0pt, leading: 0.5em)
  pad(x: 4mm, top: 2pt, align(center, it))
}


// -----------------------------------------------------------------------------
// 5. Hilfsfunktion: Gruppiertes Inhalts- & Autorenverzeichnis (mit Füllpunkten)
// -----------------------------------------------------------------------------
#let _render_jahrbuch_verzeichnisse() = context {
  let items = query(<jb-beitrag>)
  if items.len() > 0 {
    let rubriken = ()
    for el in items {
      let r = el.value.rubrik
      if r not in rubriken { rubriken.push(r) }
    }

    block(width: 100%, sticky: true, breakable: false, below: 0.6cm)[
      #align(center, text(size: 14pt, weight: "bold")[Inhaltsverzeichnis])
    ]

    for r in rubriken {
      if r != "" {
        block(width: 100%, sticky: true, breakable: false, below: 0.3cm)[
          #align(center, text(size: 11pt, weight: "bold", r))
        ]
      }
      for el in items.filter(x => x.value.rubrik == r) {
        let m = el.value
        let p = counter(page).at(el.location()).first()
        block(breakable: false, below: 0.9em)[
          #set text(size: 8.5pt)
          #set par(first-line-indent: 0pt, justify: false, leading: 0.55em)
          #if m.autor != "" [#emph(m.autor) \ ]
          #jb_einzeilig(m.titel)#if m.untertitel != "" [#text(weight: "bold", size: 9.5pt)[ · ] #jb_einzeilig(m.untertitel)]#h(4pt)#box(width: 1fr, repeat(gap: 2.5pt)[.])#h(4pt)#p
        ]
      }
      v(0.4cm, weak: true)
    }

    let autoren_roh = ()
    let gesehen = (:)

    for el in items {
      let m = el.value
      let liste = if type(m.autor_sort) == array {
        m.autor_sort
      } else if type(m.autor_sort) == str and m.autor_sort != "" {
        (m.autor_sort,)
      } else {
        ()
      }

      for eintrag in liste {
        let teile = eintrag.split("|")
        let name = teile.at(0).trim()
        let ort = if teile.len() > 1 { teile.at(1).trim() } else { m.ort }
        let key = lower(name)
        if name != "" and not (key in gesehen) {
          gesehen.insert(key, true)
          autoren_roh.push((name: name, ort: ort))
        }
      }
    }

    let autoren = autoren_roh.sorted(key: x => lower(x.name))

    if autoren.len() > 0 {
      block(width: 100%, sticky: true, breakable: false, above: 0.5cm, below: 0.3cm)[
        #align(center, text(size: 12pt, weight: "bold")[Autorenverzeichnis])
      ]
      for a in autoren {
        align(center)[
          #block(width: 80%, breakable: false, below: 0.35em)[
            #set align(left)
            #set text(size: 8.5pt)
            #set par(first-line-indent: 0pt, justify: false)
            #a.name#h(4pt)#box(width: 1fr, repeat(gap: 2.5pt)[.])#h(4pt)#a.ort
          ]
        ]
      }
    }
	let info_blocks = query(<jb-nach-autoren>)
    for el in info_blocks {
      v(0.7cm)
      block(
        width: 100%,
        stroke: 0.45pt + cmyk_black,
        inset: (x: 8pt, y: 7pt),
        breakable: false,
      )[
        #set text(size: 8.5pt, fill: cmyk_black)
        #set par(first-line-indent: 0pt, justify: true, leading: 0.55em, spacing: 0.45em)
        #el.value
      ]
    }
  } else if show_toc {
    outline(indent: auto, title: if doc_lang == "de" { "Inhaltsverzeichnis" } else { "Contents" })
  }
}

// -----------------------------------------------------------------------------
// 6. Optionale Titelei (S. 1-4) & Verzeichnisse (S. 5)
// -----------------------------------------------------------------------------
#if show_frontmatter {
  // S. 1: Schmutztitel
  v(30%)
  align(center)[
    #set par(first-line-indent: 0pt, justify: false)
    #text(size: 14pt, weight: "bold")[#jb_zeilen(series_title)]
  ]
  pagebreak()

  // S. 2: Vakatseite
  v(1fr)
  pagebreak()

  // S. 3: Haupttitel
  align(center)[
    #set par(first-line-indent: 0pt, justify: false)
    #if signet_pfad != "" [
      #no-frame[#image(signet_pfad, width: 32mm)]
      #v(1.2cm)
    ] else [
      #v(3.2cm)
    ]
    #text(size: 16pt, weight: "bold")[#jb_zeilen(series_title)]
    #if book_subtitle != "" [
      #v(0.45cm)
      #text(size: 11.5pt)[#jb_zeilen(book_subtitle)]
    ]
    #if band_nr != "" or band_jahr != "" [
      #v(0.8cm)
      #text(size: 12pt)[
        #if band_nr != "" [Band #band_nr]
        #if band_nr != "" and band_jahr != "" [ · ]
        #if band_jahr != "" [#band_jahr]
      ]
    ]
    #v(1fr)
    #if book_editor != "" [
      #jb_zeilen(book_editor)
      #v(0.5cm)
      #line(length: 60%, stroke: 0.4pt + cmyk_black)
      #v(0.5cm)
    ]
    #if book_imprint != "" [#jb_zeilen(book_imprint)] else if band_jahr != "" [#band_jahr]
  ]
  pagebreak()

  // S. 4: Impressum (bevorzugt ::: impressum aus dem Manuskript, sonst projekt.yaml)
  context {
    let imp_blocks = query(<jb-impressum>)
    set text(size: 9pt)
    set par(first-line-indent: 0pt, justify: false, leading: 0.6em, spacing: 0.55em)
    // Logos im Impressum ohne Abbildungsrahmen & ohne Abb.-Zähler
    show figure: it => it.body
    if imp_blocks.len() > 0 {
      for el in imp_blocks {
        no-frame[#el.value]
      }
    } else {
      v(1fr)
      if publisher_info != "" [
        #publisher_info.replace("\\n", "\n")
        #v(0.8em)
      ]
      if band_issn != "" [ISSN #band_issn \ ]
      if band_isbn != "" [ISBN #band_isbn]
    }
  }
  pagebreak()

  // S. 5: Automatisches Inhalts- & Autorenverzeichnis
  _render_jahrbuch_verzeichnisse()
} else if show_toc {
  _render_jahrbuch_verzeichnisse()
  start_rechts()
}

// -----------------------------------------------------------------------------
// 7. Manuskript-Inhalt aus SchreibmaschinePY (Pandoc -> content.typ)
//    Module aus ExportOptions.typst_imports werden automatisch vorangestellt.
//    Bildrahmen werden zentral über image_style.typ gesteuert.
// -----------------------------------------------------------------------------
#include "content.typ"