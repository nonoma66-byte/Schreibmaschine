// =============================================================================
// SchreibmaschinePY — Modulare Jahrbuch- & Sammelband-Bausteine
// Ablage: assets/templates/jahrbuch_bausteine.typ
// Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden
// und bietet auch in Standard-Buchvorlagen einen sauberen neutralen Fallback.
// =============================================================================

#let cmyk_black = cmyk(0%, 0%, 0%, 100%)

// -----------------------------------------------------------------------------
// 1. Automatische Satzspiegel-Berechnung (KOMA-Script DIV-Prinzip + BCOR)
// -----------------------------------------------------------------------------
#let satzspiegel(width, height, div: 10, bcor: 0mm) = {
  let step_x = (width - bcor) / div
  let step_y = height / div
  (
    inside: step_x + bcor,
    outside: 2 * step_x,
    top: step_y,
    bottom: 2 * step_y,
  )
}

// -----------------------------------------------------------------------------
// 2. Rechter Seitenstart (nativ über pagebreak(to: "odd"), ohne Layout-Schleife)
//    Markiert übersprungene linke Vakatseiten über ein Label-Paar für den Footer.
// -----------------------------------------------------------------------------
#let start_rechts() = {
  [#metadata("before") <jb-before-rechts>]
  pagebreak(to: "odd", weak: true)
  [#metadata("after") <jb-after-rechts>]
}

// -----------------------------------------------------------------------------
// 3. Beitragskopf (ersetzt manuelle Kapitelköpfe & Zähler-Resets)
// -----------------------------------------------------------------------------
#let beitrag(
  rubrik: "Aufsätze",
  autor: "",
  autor_sort: "",
  ort: "",
  titel: "",
  untertitel: "",
  reihe: auto,
  band: auto,
  jahr: auto,
) = {
  let _reihe = if reihe == auto {
    sys.inputs.at("series_title", default: sys.inputs.at("title", default: ""))
  } else {
    reihe
  }
  let _band = if band == auto {
    sys.inputs.at("volume", default: sys.inputs.at("band", default: ""))
  } else {
    band
  }
  let _jahr = if jahr == auto {
    sys.inputs.at("year", default: sys.inputs.at("jahr", default: ""))
  } else {
    jahr
  }

  start_rechts()

  // Zähler pro Beitrag neu starten
  counter(footnote).update(0)
  counter(figure.where(kind: image)).update(0)
  counter(figure.where(kind: table)).update(0)

  // Unsichtbare Metadaten für gruppiertes Inhalts- & Autorenverzeichnis
  [#metadata((
    rubrik: rubrik,
    autor: autor,
    autor_sort: if autor_sort != "" { autor_sort } else { autor },
    ort: ort,
    titel: titel,
    untertitel: untertitel,
  )) <jb-beitrag>]

  // Laufender Reihenkopf + Trennlinie + Rubrik
  let kopfzeile = if _reihe != "" {
    _reihe + if _band != "" { " " + _band } else { "" } + if _jahr != "" { " (" + _jahr + ")" } else { "" }
  } else {
    ""
  }

  if kopfzeile != "" or rubrik != "" {
    align(center)[
      #set par(first-line-indent: 0pt, justify: false)
      #if kopfzeile != "" [
        #kopfzeile
        #v(-0.4em)
        #line(length: 100%, stroke: 0.4pt + cmyk_black)
        #v(0.2em)
      ]
      #if rubrik != "" [
        #smallcaps(rubrik)
      ]
    ]
  }

  // Haupttitel, optionaler Untertitel, Autor & Ort
  // Als echter block(..., sticky: true), damit der erste Absatz danach nicht eingerückt wird
  block(width: 100%, above: 0.45cm, below: 0.75cm, sticky: true)[
    #align(center)[
      #set par(first-line-indent: 0pt, justify: false)
      #if titel != "" [
        #text(size: 14pt, weight: "bold", titel)
      ]
      #if untertitel != "" [
        #v(0.35em)
        #text(size: 12pt, weight: "bold", untertitel)
      ]
      #if autor != "" [
        #v(0.55em)
        Von #autor#if ort != "" [, #ort]
      ]
    ]
  ]
}

// -----------------------------------------------------------------------------
// 4. Abbildungen: Einzelbild & 2er-/3er-/4er-Bildreihe
// -----------------------------------------------------------------------------
#let _clean_path(p) = p.replace(regex("^(\\.\\.?/)+"), "")

#let _cap_mit_quelle(text_body, quelle) = [
  #text_body
  #if quelle != none and quelle != "" [
    #linebreak()
    #text(size: 7.2pt, style: "normal")[#quelle]
  ]
]

// Einzelbild: #bild("bilder/x.jpg", [Beschreibung], quelle: [Quelle: ...], width: 80%)
#let bild(
  pfad,
  beschreibung,
  quelle: none,
  width: 100%,
  placement: auto,
) = {
  figure(
    placement: placement,
    kind: image,
    supplement: [Abb.],
    caption: _cap_mit_quelle(beschreibung, quelle),
    image(_clean_path(pfad), width: width),
  )
}

// Mehrere Bilder nebeneinander auf gleicher Höhe mit optionalen (a)/(b)/(c)-Untertiteln
// Aufruf: #bildreihe((("a.jpg", "Text A"), ("b.jpg", "Text B")), [Gesamt], quelle: [...])
#let bildreihe(
  eintraege,
  beschreibung,
  quelle: none,
  hoehe: 4.5cm,
  abstand: 3.5mm,
  buchstaben: true,
  placement: auto,
) = {
  let labels = ("a", "b", "c", "d", "e", "f")
  let cols = range(eintraege.len()).map(_ => 1fr)

  figure(
    placement: placement,
    kind: image,
    supplement: [Abb.],
    caption: _cap_mit_quelle(beschreibung, quelle),
    grid(
      columns: cols,
      column-gutter: abstand,
      align: top + center,
      ..eintraege.enumerate().map(((i, item)) => {
        let pfad = if type(item) == array { item.at(0) } else { item }
        let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
        let prefix = if buchstaben and i < labels.len() { "(" + labels.at(i) + ") " } else { "" }

        stack(
          dir: ttb,
          spacing: 3pt,
          image(_clean_path(pfad), height: hoehe),
          if sub != "" or buchstaben [
            #set text(size: 8pt, style: "italic")
            #set par(justify: false, first-line-indent: 0pt, leading: 0.45em)
            #align(center)[#prefix#sub]
          ],
        )
      }),
    ),
  )
}

// -----------------------------------------------------------------------------
// 5. Korrespondenzanschrift am Beitragsende
// -----------------------------------------------------------------------------
#let korrespondenz(..zeilen, label: "Korrespondenzanschrift:") = {
  v(1fr)
  block(breakable: false)[
    #set par(first-line-indent: 0pt, justify: false, leading: 0.55em)
    #underline[#label] \
    #zeilen.pos().join(linebreak())
  ]
}
