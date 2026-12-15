// =============================================================================
// SchreibmaschinePY — Modulare Jahrbuch- & Sammelband-Bausteine
// Ablage: assets/templates/jahrbuch_bausteine.typ
// Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden
// und bietet auch in Standard-Buchvorlagen einen sauberen neutralen Fallback.
// =============================================================================

#import "image_style.typ": no-frame, frame-box, wrap-content

// Wandelt "\" in echte Zeilenumbrüche (für Titelblatt & Beitragskopf) bzw. Leerzeichen (für Verzeichnisse)
#let jb_zeilen(txt) = txt.split("\\").map(s => s.trim()).filter(s => s != "").join(linebreak())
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

// Mehrere Bilder nebeneinander (oder im Raster) mit optionalen (a)/(b)/(c)-Untertiteln
// Modi: "klassisch" (Standard bei Auslassung), "proportional", "einpassen", "kacheln"
#let _bildreihe_abs_len(val, ref_w) = {
  if type(val) == ratio {
    ref_w * val
  } else if type(val) == relative {
    ref_w * val.ratio + val.length.to-absolute()
  } else {
    val.to-absolute()
  }
}

#let bildreihe(
  eintraege,
  beschreibung,
  quelle: none,
  hoehe: 4.5cm,
  abstand: 3.5mm,
  zeilenabstand: 4.5mm,
  buchstaben: true,
  rahmen: true,
  modus: "klassisch",
  ausrichtung: bottom,
  spalten: auto,
  placement: auto,
) = {
  let total = eintraege.len()
  if total == 0 {
    return []
  }

  let mode_raw = lower(str(modus).trim())
  let mode = if mode_raw == "proportional" {
    "proportional"
  } else if mode_raw in ("einpassen", "contain", "skalieren") {
    "einpassen"
  } else if mode_raw in ("kacheln", "zuschneiden", "cover") {
    "kacheln"
  } else {
    "klassisch"
  }

  let v_align = if ausrichtung == top or ausrichtung == "oben" or ausrichtung == "top" {
    top
  } else if ausrichtung == horizon or ausrichtung == center or ausrichtung == "mitte" or ausrichtung == "center" or ausrichtung == "horizon" {
    horizon
  } else {
    bottom
  }

  let has_fixed_cols = spalten != auto and spalten != none
  let max_cols = if not has_fixed_cols {
    total
  } else {
    let s = if type(spalten) == int { spalten } else { int(str(spalten)) }
    calc.max(1, calc.min(total, s))
  }

  let indexed = eintraege.enumerate()
  let rows = ()
  let pos = 0
  while pos < total {
    let end = calc.min(pos + max_cols, total)
    rows.push(indexed.slice(pos, end))
    pos = end
  }

  let render_sub(i, sub) = {
    let prefix = if buchstaben {
      if i < 26 { "(" + str.from-unicode(97 + i) + ") " } else { "(" + str(i + 1) + ") " }
    } else {
      ""
    }
    [
      #set text(size: 8pt, style: "italic")
      #set par(justify: false, first-line-indent: 0pt, leading: 0.45em)
      #align(center)[#prefix#if type(sub) == str { jb_zeilen(sub) } else { sub }]
    ]
  }

  let probe_h = 1000pt
  let measure_item(pfad) = {
    let p = measure(image(_clean_path(pfad), height: probe_h))
    let f_ex = calc.max(0pt, p.height - probe_h)
    let raw_w = calc.max(1pt, p.width - f_ex)
    (aspect: raw_w / probe_h, frame_extra: f_ex)
  }

  let body_grid = if mode == "klassisch" and not has_fixed_cols {
    let cols = range(total).map(_ => 1fr)
    grid(
      columns: cols,
      column-gutter: abstand,
      align: top + center,
      ..indexed.map(((i, item)) => {
        let pfad = if type(item) == array { item.at(0) } else { item }
        let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
        stack(
          dir: ttb,
          spacing: 3pt,
          align(center, image(_clean_path(pfad), height: hoehe)),
          ..if sub != "" or buchstaben { (render_sub(i, sub),) } else { () },
        )
      }),
    )
  } else {
    layout(avail => {
      let avail_w = avail.width
      let gap = _bildreihe_abs_len(abstand, avail_w)
      let target_h = _bildreihe_abs_len(hoehe, avail_w)
      let col_w = (avail_w - (max_cols - 1) * gap) / max_cols

      let rendered_rows = rows.map(row => {
        let k = row.len()

        if mode == "klassisch" {
          align(center, grid(
            columns: range(k).map(_ => col_w),
            column-gutter: gap,
            align: top + center,
            ..row.map(((i, item)) => {
              let pfad = if type(item) == array { item.at(0) } else { item }
              let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
              stack(
                dir: ttb,
                spacing: 3pt,
                align(center, image(_clean_path(pfad), height: target_h)),
                ..if sub != "" or buchstaben { (render_sub(i, sub),) } else { () },
              )
            }),
          ))
        } else if mode == "proportional" {
          let infos = row.map(((_, item)) => {
            let pfad = if type(item) == array { item.at(0) } else { item }
            measure_item(pfad)
          })
          let sum_aspect = infos.map(x => x.aspect).sum()
          let sum_frame = infos.map(x => x.frame_extra).sum()
          let avail_img_w = calc.max(1cm, avail_w - (k - 1) * gap - sum_frame - 0.2pt)
          let row_h = calc.max(0.5cm, calc.min(target_h, avail_img_w / calc.max(0.01, sum_aspect)))
          let col_widths = infos.map(x => row_h * x.aspect + x.frame_extra)

          align(center, grid(
            columns: col_widths,
            column-gutter: gap,
            align: top + center,
            ..row.enumerate().map(((j, (i, item))) => {
              let pfad = if type(item) == array { item.at(0) } else { item }
              let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
              stack(
                dir: ttb,
                spacing: 3pt,
                align(center, image(_clean_path(pfad), height: row_h)),
                ..if sub != "" or buchstaben { (render_sub(i, sub),) } else { () },
              )
            }),
          ))
        } else if mode == "einpassen" {
          let specs = row.map(((_, item)) => {
            let pfad = if type(item) == array { item.at(0) } else { item }
            let info = measure_item(pfad)
            let max_img_w = calc.max(0.5cm, col_w - info.frame_extra - 0.1pt)
            let nat_w = target_h * info.aspect
            if nat_w <= max_img_w {
              (use_height: true, max_img_w: max_img_w, total_h: target_h + info.frame_extra)
            } else {
              (use_height: false, max_img_w: max_img_w, total_h: max_img_w / calc.max(0.01, info.aspect) + info.frame_extra)
            }
          })
          let slot_h = calc.max(..specs.map(s => s.total_h))

          align(center, grid(
            columns: range(k).map(_ => col_w),
            column-gutter: gap,
            align: top + center,
            ..row.enumerate().map(((j, (i, item))) => {
              let pfad = if type(item) == array { item.at(0) } else { item }
              let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
              let sp = specs.at(j)
              let img_el = if sp.use_height {
                image(_clean_path(pfad), height: target_h)
              } else {
                image(_clean_path(pfad), width: sp.max_img_w)
              }
              stack(
                dir: ttb,
                spacing: 3pt,
                box(width: col_w, height: slot_h, align(center + v_align, img_el)),
                ..if sub != "" or buchstaben { (render_sub(i, sub),) } else { () },
              )
            }),
          ))
        } else {
          // mode == "kacheln"
          let first_item = row.at(0).at(1)
          let first_pfad = if type(first_item) == array { first_item.at(0) } else { first_item }
          let f_ex = measure_item(first_pfad).frame_extra
          let tile_w = calc.max(0.5cm, col_w - f_ex - 0.1pt)

          align(center, grid(
            columns: range(k).map(_ => col_w),
            column-gutter: gap,
            align: top + center,
            ..row.map(((i, item)) => {
              let pfad = if type(item) == array { item.at(0) } else { item }
              let sub = if type(item) == array and item.len() > 1 { item.at(1) } else { "" }
              stack(
                dir: ttb,
                spacing: 3pt,
                align(center, image(_clean_path(pfad), width: tile_w, height: target_h, fit: "cover")),
                ..if sub != "" or buchstaben { (render_sub(i, sub),) } else { () },
              )
            }),
          ))
        }
      })

      if rendered_rows.len() == 1 {
        rendered_rows.at(0)
      } else {
        stack(dir: ttb, spacing: zeilenabstand, ..rendered_rows)
      }
    })
  }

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
