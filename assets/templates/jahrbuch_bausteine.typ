// =============================================================================
// SchreibmaschinePY — Modulare Jahrbuch- & Sammelband-Bausteine
// Ablage: assets/templates/jahrbuch_bausteine.typ
// Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden
// und bietet auch in Standard-Buchvorlagen einen sauberen neutralen Fallback.
// =============================================================================

#import "@preview/wrap-it:0.1.1": wrap-content
#import "image_style.typ": no-frame, frame-box

// Wandelt "\" in echte Zeilenumbrüche (für Titelblatt & Beitragskopf) bzw. Leerzeichen (für Verzeichnisse)
#let jb_zeilen(txt) = txt.split("\\").map(s => s.trim()).join(linebreak())
#let jb_einzeilig(txt) = txt.split("\\").map(s => s.trim()).filter(s => s != "").join(" ")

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
  autor_sort: auto,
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

  let _autoren_sort = if autor_sort == auto {
    if autor != "" { (autor,) } else { () }
  } else if type(autor_sort) == array {
    autor_sort.filter(s => s != "")
  } else if type(autor_sort) == str and autor_sort != "" {
    (autor_sort,)
  } else {
    ()
  }

  // Unsichtbare Metadaten für gruppiertes Inhalts- & Autorenverzeichnis
  [#metadata((
    rubrik: rubrik,
    autor: autor,
    autor_sort: _autoren_sort,
    ort: ort,
    titel: titel,
    untertitel: untertitel,
  )) <jb-beitrag>]

  // Laufender Reihenkopf + Trennlinie + Rubrik
  let _reihe_clean = jb_einzeilig(_reihe)
  let kopfzeile = if _reihe_clean != "" {
    _reihe_clean + if _band != "" { " " + _band } else { "" } + if _jahr != "" { " (" + _jahr + ")" } else { "" }
  } else {
    ""
  }

  if kopfzeile != "" or rubrik != "" {
    align(center)[
	  #set text(size: 9.5pt)
      #set par(first-line-indent: 0pt, justify: false)
      #if kopfzeile != "" [
        #kopfzeile
        #v(-0.1em)
        #line(length: 100%, stroke: 0.4pt + cmyk_black)
        #v(-0.1em)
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
        #text(size: 14pt, weight: "bold", jb_zeilen(titel))
      ]
      #if untertitel != "" [
        #v(0.35em)
        #text(size: 12pt, weight: "bold", jb_zeilen(untertitel))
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

// Einzelbild: #bild("bilder/x.jpg", [Beschreibung], quelle: [Quelle: ...], width: 80%, rahmen: true)
#let bild(
  pfad,
  beschreibung,
  quelle: none,
  width: 100%,
  rahmen: true,
  placement: auto,
) = {
  let body_img = image(_clean_path(pfad), width: width)
  figure(
    placement: placement,
    kind: image,
    supplement: [Abb.],
    caption: _cap_mit_quelle(beschreibung, quelle),
    if rahmen {
      body_img
    } else {
      [#state("sm-no-frame", false).update(true)#body_img#state("sm-no-frame", false).update(false)]
    },
  )
}

// Mehrere Bilder nebeneinander auf gleicher Höhe mit optionalen (a)/(b)/(c)-Untertiteln
#let bildreihe(
  eintraege,
  beschreibung,
  quelle: none,
  hoehe: 4.5cm,
  abstand: 3.5mm,
  buchstaben: true,
  rahmen: true,
  placement: auto,
) = {
  let labels = ("a", "b", "c", "d", "e", "f")
  let cols = range(eintraege.len()).map(_ => 1fr)
  let body_grid = grid(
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
        align(center, image(_clean_path(pfad), height: hoehe)),
        if sub != "" or buchstaben [
          #set text(size: 8pt, style: "italic")
          #set par(justify: false, first-line-indent: 0pt, leading: 0.45em)
          #align(center)[#prefix#if type(sub) == str { jb_zeilen(sub) } else { sub }]
        ],
      )
    }),
  )

  figure(
    placement: placement,
    kind: image,
    supplement: [Abb.],
    caption: _cap_mit_quelle(beschreibung, quelle),
    if rahmen { body_grid } else { no-frame(body_grid) },
  )
}

// Textumflossenes Bild (z. B. Buchcover bei Rezensionen, bündig zur Textoberkante)
#let umfluss(
  pfad,
  body,
  breite: 3.8cm,
  seite: left,
  abstand: 4.5mm,
  rahmen: true,
  versatz: 0.22em,
  oben: 0.62em,
  unten: 0pt,
) = {
  let raw_img = no-frame(image(_clean_path(pfad), width: breite))
  let framed = if rahmen {
    frame-box(raw_img, stroke_col: cmyk_black)
  } else {
    raw_img
  }
  parbreak()
  block(width: 100%, above: oben, below: 0.62em)[
    #wrap-content(
      pad(top: versatz, bottom: unten, framed),
      body,
      align: top + seite,
      column-gutter: abstand,
      row-gutter: 0.35em,
    )
  ]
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
