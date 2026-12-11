// SchreibmaschinePY — Zentrales Tabellen-Styling für Buchdruck & Geschäftsbriefe
// Unterstützt ein- und mehrzeilige Tabellenköpfe (table.header), verbundene Zellen
// (colspan/rowspan) sowie optionale Pro-Tabelle-Stilüberschreibungen via #with-table-style(...).

#let table_border = sys.inputs.at("table_border", default: "booktabs")       // booktabs | horizontal | grid | none
#let table_zebra = sys.inputs.at("table_zebra", default: "none")             // none | rows | cols
#let table_header_bg = sys.inputs.at("table_header_bg", default: "#EAE6DC")  // Hex-Farbe oder "none"
#let table_zebra_bg = sys.inputs.at("table_zebra_bg", default: "#F5F3EE")    // Dezenter Streifen-Ton
#let table_footer_hl = sys.inputs.at("table_footer_hl", default: "false") == "true"
#let table_density = sys.inputs.at("table_density", default: "normal")       // compact | normal | airy
#let table_caption_pos = sys.inputs.at("table_caption_pos", default: "top")  // top | bottom
#let table_full_width = sys.inputs.at("table_full_width", default: "true") == "true"

#let _sm_table_opts = state("sm-table-opts", (:))

// Optionale Pro-Tabelle-Überschreibungen (nicht gesetzte Parameter erben den Dokument-Standard)
#let with-table-style(
  border: auto,
  zebra: auto,
  header_bg: auto,
  zebra_bg: auto,
  density: auto,
  stroke_width: auto,
  caption_pos: auto,
  full_width: auto,
  footer_hl: auto,
  body,
) = {
  let opts = (:)
  if border != auto { opts.insert("border", border) }
  if zebra != auto { opts.insert("zebra", zebra) }
  if header_bg != auto { opts.insert("header_bg", header_bg) }
  if zebra_bg != auto { opts.insert("zebra_bg", zebra_bg) }
  if density != auto { opts.insert("density", density) }
  if stroke_width != auto { opts.insert("stroke_width", stroke_width) }
  if caption_pos != auto { opts.insert("caption_pos", caption_pos) }
  if full_width != auto { opts.insert("full_width", full_width) }
  if footer_hl != auto { opts.insert("footer_hl", footer_hl) }

  _sm_table_opts.update(opts)
  if caption_pos != auto [
    #show figure.where(kind: table): set figure.caption(
      position: if caption_pos == "bottom" { bottom } else { top },
    )
    #body
  ] else [
    #body
  ]
  _sm_table_opts.update((:))
}

#let _parse_color(hex_str) = {
  if hex_str == "" or hex_str == "none" {
    none
  } else {
    rgb(hex_str)
  }
}

#let _count_slots(items) = {
  let slots = 0
  for item in items {
    if item.func() == table.hline or item.func() == table.vline {
      continue
    }
    if item.func() == table.cell {
      let cf = item.fields()
      slots += cf.at("colspan", default: 1) * cf.at("rowspan", default: 1)
    } else if item.func() == table.header or item.func() == table.footer {
      slots += _count_slots(item.children)
    } else {
      slots += 1
    }
  }
  slots
}

#let _count_header_rows(children, ncols) = {
  let has_header = false
  let slots = 0
  for ch in children {
    if ch.func() == table.header {
      has_header = true
      slots += _count_slots(ch.children)
    }
  }
  if has_header {
    calc.max(1, int(calc.round(slots / calc.max(1, ncols))))
  } else {
    0
  }
}

#let _count_total_rows(children, ncols) = {
  let slots = _count_slots(children)
  calc.max(0, int(calc.round(slots / calc.max(1, ncols))))
}

#let _apply_header_bold(n, body) = {
  if n <= 0 {
    body
  } else {
    show table.cell.where(y: n - 1): set text(weight: "bold")
    _apply_header_bold(n - 1, body)
  }
}

#let _inject_header_rule(children, mid_stroke) = {
  children.map(ch => {
    if ch.func() == table.header {
      let hf = ch.fields()
      let h_children = if "children" in hf { hf.remove("children") } else { () }
      table.header(..hf, ..h_children, table.hline(stroke: mid_stroke))
    } else {
      ch
    }
  })
}

#let apply-table-style(doc) = {
  // Tabellenbeschriftung oben oder unten (Dokument-Standard)
  show figure.where(kind: table): set figure.caption(
    position: if table_caption_pos == "bottom" { bottom } else { top },
  )

  // Einheitliches Styling für alle Tabellen (Pandoc-Djot & erweiterte Typst-Tabellen)
  show table: it => context {
    if it.has("label") and it.label == <sm-styled-table> {
      return it
    }

    let opts = _sm_table_opts.get()
    let eff_border = opts.at("border", default: table_border)
    let eff_zebra = opts.at("zebra", default: table_zebra)
    let eff_header_bg = opts.at("header_bg", default: table_header_bg)
    let eff_zebra_bg = opts.at("zebra_bg", default: table_zebra_bg)
    let eff_density = opts.at("density", default: table_density)
    let eff_full_width = opts.at("full_width", default: table_full_width)
    let eff_footer_hl = opts.at("footer_hl", default: table_footer_hl)
    let eff_sw = opts.at("stroke_width", default: auto)

    let header_fill = _parse_color(eff_header_bg)
    let zebra_fill = _parse_color(eff_zebra_bg)
    let footer_fill = if header_fill != none { header_fill } else { zebra_fill }

    let cell_inset = if eff_density == "compact" {
      (x: 5pt, y: 3.5pt)
    } else if eff_density == "airy" {
      (x: 9pt, y: 7pt)
    } else {
      (x: 7pt, y: 5pt)
    }

    let cols = if type(it.columns) == int {
      range(it.columns).map(_ => auto)
    } else if type(it.columns) == array {
      it.columns
    } else {
      (it.columns,)
    }
    let ncols = calc.max(1, cols.len())
    let final_cols = if eff_full_width and cols.len() > 0 and cols.all(c => c == auto) {
      cols.map(_ => 1fr)
    } else if not eff_full_width and cols.len() > 0 and cols.all(c => c == 1fr) {
      cols.map(_ => auto)
    } else {
      cols
    }

    let fields = it.fields()
    let children = if "children" in fields { fields.remove("children") } else { () }
    if "columns" in fields { let _ = fields.remove("columns") }
    if "label" in fields { let _ = fields.remove("label") }

    let h_rows = _count_header_rows(children, ncols)
    let total_rows = _count_total_rows(children, ncols)
    let has_footer_hl = eff_footer_hl and total_rows > h_rows and total_rows >= 2
    // In Typst enthält it.fields() immer Standardwerte (stroke: 1pt + black, fill: none, inset: 0% + 5pt)
    let has_custom_stroke = repr(it.stroke) != "1pt + black"
    let has_custom_fill = it.fill != none
    let has_custom_inset = repr(it.inset) != "0% + 5pt"

    // Strichstärken (Standard oder nutzerdefiniert via stroke_width)
    let grid_w = if eff_sw != auto { eff_sw } else { 0.5pt }
    let inner_w = if eff_sw != auto { eff_sw } else { 0.4pt }
    let mid_w = if eff_sw != auto { eff_sw * 1.3 } else { 0.65pt }
    let outer_w = if eff_sw != auto { eff_sw * 1.8 } else { 1.0pt }

    let styled_children = children
    let auto_stroke = none

    if not has_custom_stroke {
      // Standard-Pandoc-table.hline() (ohne eigenes stroke) entfernen, damit Booktabs/Grid sauber wirken
      styled_children = styled_children.filter(ch => {
        if ch.func() == table.hline {
          let hf = ch.fields()
          hf.at("stroke", default: auto) != auto and hf.at("stroke", default: 1pt + black) != (1pt + black)
        } else {
          true
        }
      })

      if eff_border == "grid" {
        auto_stroke = grid_w + luma(160)
      } else if eff_border == "horizontal" {
        auto_stroke = (x, y) => (
          top: none,
          bottom: inner_w + luma(195),
          left: none,
          right: none,
        )
        if h_rows > 0 {
          styled_children = _inject_header_rule(styled_children, mid_w + luma(90))
        }
        styled_children = (
          table.hline(y: 0, stroke: outer_w + luma(60)),
          ..styled_children,
          table.hline(stroke: outer_w + luma(50)),
        )
      } else if eff_border == "none" {
        auto_stroke = none
      } else {
        // Standard: Buchdruck (Booktabs) — durchgängige Linien auch bei rowspan im Tabellenkopf
        auto_stroke = none
        if h_rows > 0 {
          styled_children = _inject_header_rule(styled_children, mid_w + luma(80))
        }
        styled_children = (
          table.hline(y: 0, stroke: outer_w + luma(50)),
          ..styled_children,
          table.hline(stroke: outer_w + luma(50)),
        )
      }
      fields.insert("stroke", auto_stroke)
    }

    let auto_fill = (x, y) => {
      if y < h_rows and header_fill != none {
        header_fill
      } else if has_footer_hl and y == total_rows - 1 and footer_fill != none {
        footer_fill
      } else if eff_zebra == "rows" and y >= h_rows and calc.odd(y - h_rows) and zebra_fill != none {
        zebra_fill
      } else if eff_zebra == "cols" and calc.odd(x) and zebra_fill != none {
        zebra_fill
      } else {
        none
      }
    }

    if not has_custom_fill {
      fields.insert("fill", auto_fill)
    }
    if not has_custom_inset {
      fields.insert("inset", cell_inset)
    }

    let rendered = _apply_header_bold(
      h_rows,
      if has_footer_hl {
        show table.cell.where(y: total_rows - 1): set text(weight: "bold")
        [#table(columns: final_cols, ..fields, ..styled_children) <sm-styled-table>]
      } else {
        [#table(columns: final_cols, ..fields, ..styled_children) <sm-styled-table>]
      },
    )

    block(
      width: 100%,
      breakable: true,
      below: 0.9em,
      above: 0.7em,
      rendered,
    )
  }

  doc
}
