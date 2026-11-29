// SchreibmaschinePY — Zentrales Tabellen-Styling für Buchdruck & Geschäftsbriefe

#let table_border = sys.inputs.at("table_border", default: "booktabs")       // booktabs | horizontal | grid | none
#let table_zebra = sys.inputs.at("table_zebra", default: "none")             // none | rows | cols
#let table_header_bg = sys.inputs.at("table_header_bg", default: "#EAE6DC")  // Hex-Farbe oder "none"
#let table_zebra_bg = sys.inputs.at("table_zebra_bg", default: "#F5F3EE")    // Dezenter Streifen-Ton
#let table_footer_hl = sys.inputs.at("table_footer_hl", default: "false") == "true"
#let table_density = sys.inputs.at("table_density", default: "normal")       // compact | normal | airy
#let table_caption_pos = sys.inputs.at("table_caption_pos", default: "top")  // top | bottom
#let table_full_width = sys.inputs.at("table_full_width", default: "true") == "true"

#let _parse_color(hex_str) = {
  if hex_str == "" or hex_str == "none" {
    none
  } else {
    rgb(hex_str)
  }
}

#let apply-table-style(doc) = {
  let header_fill = _parse_color(table_header_bg)
  let zebra_fill = _parse_color(table_zebra_bg)

  let cell_inset = if table_density == "compact" {
    (x: 5pt, y: 3.5pt)
  } else if table_density == "airy" {
    (x: 9pt, y: 7pt)
  } else {
    (x: 7pt, y: 5pt)
  }

  // Tabellenbeschriftung oben oder unten
  show figure.where(kind: table): set figure.caption(
    position: if table_caption_pos == "bottom" { bottom } else { top },
  )

  // Grund-Styling für alle Tabellen
  set table(
    inset: cell_inset,
    stroke: (x, y) => {
      if table_border == "grid" {
        0.5pt + luma(160)
      } else if table_border == "horizontal" {
        (
          top: if y == 0 { 0.9pt + luma(60) } else { 0.4pt + luma(195) },
          bottom: 0.4pt + luma(195),
          left: none,
          right: none,
        )
      } else if table_border == "none" {
        none
      } else {
        // Standard: Buchdruck (Booktabs)
        (
          top: if y == 0 { 1.0pt + luma(50) } else { none },
          bottom: if y == 0 { 0.6pt + luma(80) } else { none },
          left: none,
          right: none,
        )
      }
    },
    fill: (x, y) => {
      if y == 0 and header_fill != none {
        header_fill
      } else if table_zebra == "rows" and y > 0 and calc.odd(y) and zebra_fill != none {
        zebra_fill
      } else if table_zebra == "cols" and calc.odd(x) and zebra_fill != none {
        zebra_fill
      } else {
        none
      }
    },
  )

  // Kopfzeile immer fett (wiederholt sich bei Seitenumbruch automatisch via Pandoc table.header)
  show table.cell.where(y: 0): set text(weight: "bold")

  // Tabellen auf volle Textbreite dehnen + untere Abschlusslinie bei Booktabs/Horizontal
  show table: it => {
    let cols = if type(it.columns) == int {
      range(it.columns).map(_ => auto)
    } else if type(it.columns) == array {
      it.columns
    } else {
      (it.columns,)
    }

    if table_full_width and cols.len() > 0 and cols.all(c => c == auto) {
      let fields = it.fields()
      let children = if "children" in fields { fields.remove("children") } else { () }
      if "columns" in fields { let _ = fields.remove("columns") }
      table(
        columns: cols.map(_ => 1fr),
        ..fields,
        ..children,
      )
    } else {
      block(
        width: 100%,
        breakable: true,
        below: 0.9em,
        above: 0.7em,
        {
          it
          if table_border == "booktabs" or table_border == "horizontal" {
            v(-0.85em)
            line(length: 100%, stroke: 1.0pt + luma(50))
          }
        },
      )
    }
  }

  doc
}