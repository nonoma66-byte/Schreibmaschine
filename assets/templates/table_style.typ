// SchreibmaschinePY — Zentrales Tabellen-Styling für Buchdruck & Geschäftsbriefe
// Unterstützt ein- und mehrzeilige Tabellenköpfe (table.header) sowie verbundene Zellen (colspan/rowspan)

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

#let _count_header_rows(children, ncols) = {
  let has_header = false
  let slots = 0
  for ch in children {
    if ch.func() == table.header {
      has_header = true
      for hc in ch.children {
        if hc.func() == table.hline or hc.func() == table.vline {
          continue
        }
        if hc.func() == table.cell {
          let cf = hc.fields()
          slots += cf.at("colspan", default: 1) * cf.at("rowspan", default: 1)
        } else {
          slots += 1
        }
      }
    }
  }
  if has_header {
    calc.max(1, int(calc.round(slots / calc.max(1, ncols))))
  } else {
    0
  }
}

#let _apply_header_bold(n, body) = {
  if n <= 0 {
    body
  } else {
    show table.cell.where(y: n - 1): set text(weight: "bold")
    _apply_header_bold(n - 1, body)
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

  // Einheitliches Styling für alle Tabellen (Pandoc-Djot & erweiterte Typst-Tabellen)
  show table: it => {
    if it.has("label") and it.label == <sm-styled-table> {
      return it
    }

    let cols = if type(it.columns) == int {
      range(it.columns).map(_ => auto)
    } else if type(it.columns) == array {
      it.columns
    } else {
      (it.columns,)
    }
    let ncols = calc.max(1, cols.len())
    let final_cols = if table_full_width and cols.len() > 0 and cols.all(c => c == auto) {
      cols.map(_ => 1fr)
    } else {
      cols
    }

    let fields = it.fields()
    let children = if "children" in fields { fields.remove("children") } else { () }
    if "columns" in fields { let _ = fields.remove("columns") }
    if "label" in fields { let _ = fields.remove("label") }

    let h_rows = _count_header_rows(children, ncols)
    let has_custom_stroke = "stroke" in fields

    let auto_stroke = (x, y) => {
      if table_border == "grid" {
        0.5pt + luma(160)
      } else if table_border == "horizontal" {
        (
          top: if y == 0 { 0.9pt + luma(60) } else { 0.4pt + luma(195) },
          bottom: if h_rows > 0 and y == h_rows - 1 { 0.7pt + luma(90) } else { 0.4pt + luma(195) },
          left: none,
          right: none,
        )
      } else if table_border == "none" {
        none
      } else {
        // Standard: Buchdruck (Booktabs)
        (
          top: if y == 0 { 1.0pt + luma(50) } else { none },
          bottom: if h_rows > 0 and y == h_rows - 1 { 0.6pt + luma(80) } else { none },
          left: none,
          right: none,
        )
      }
    }

    let auto_fill = (x, y) => {
      if y < h_rows and header_fill != none {
        header_fill
      } else if table_zebra == "rows" and y >= h_rows and calc.odd(y - h_rows) and zebra_fill != none {
        zebra_fill
      } else if table_zebra == "cols" and calc.odd(x) and zebra_fill != none {
        zebra_fill
      } else {
        none
      }
    }

    if not ("stroke" in fields) {
      fields.insert("stroke", auto_stroke)
    }
    if not ("fill" in fields) {
      fields.insert("fill", auto_fill)
    }
    if not ("inset" in fields) {
      fields.insert("inset", cell_inset)
    }

    block(
      width: 100%,
      breakable: true,
      below: 0.9em,
      above: 0.7em,
      _apply_header_bold(
        h_rows,
        {
          [#table(columns: final_cols, ..fields, ..children) <sm-styled-table>]
          if not has_custom_stroke and (table_border == "booktabs" or table_border == "horizontal") {
            v(-0.85em)
            line(length: 100%, stroke: 1.0pt + luma(50))
          }
        },
      ),
    )
  }

  doc
}