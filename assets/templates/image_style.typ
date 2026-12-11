// SchreibmaschinePY — Zentrales Abbildungs-Styling (Rahmen & Ausnahmen)
// Nutzt echte Außenrahmen-Geometrie (analog zu LaTeX \fbox mit fboxsep=0pt).

#let default_frame_width = 0.4pt

#let _parse_pt(val, fallback) = {
  let s = lower(val.trim()).replace("pt", "")
  if s == "" { fallback } else { float(s) * 1pt }
}

#let _parse_img_color(val) = {
  let s = lower(val.trim())
  if s == "" or s == "cmyk" or s == "black" {
    cmyk(0%, 0%, 0%, 100%)
  } else if s.starts-with("#") {
    rgb(s)
  } else {
    cmyk(0%, 0%, 0%, 100%)
  }
}

#let sm_no_frame = state("sm-no-frame", false)

#let no-frame(body) = {
  sm_no_frame.update(true)
  body
  sm_no_frame.update(false)
}

// Zeichnet einen exakt anliegenden Außenrahmen ohne Überlappung mit dem Bild
#let frame-box(body, stroke_w: default_frame_width, stroke_col: cmyk(0%, 0%, 0%, 100%)) = {
  box(
    inset: stroke_w,
    outset: -stroke_w / 2,
    stroke: stroke_w + stroke_col,
    body,
  )
}

#let apply-image-style(doc, default_frame: true) = {
  let raw_frame = lower(sys.inputs.at("frame_images", default: sys.inputs.at("image_frame", default: "")).trim())
  let use_frame = if raw_frame == "true" {
    true
  } else if raw_frame == "false" {
    false
  } else {
    default_frame
  }

  let stroke_w = _parse_pt(sys.inputs.at("image_frame_width", default: ""), default_frame_width)
  let stroke_col = _parse_img_color(sys.inputs.at("image_frame_color", default: "cmyk"))

  show figure.where(kind: image): set par(first-line-indent: 0pt)

  show image: img => context {
    if use_frame and not sm_no_frame.get() {
      frame-box(img, stroke_w: stroke_w, stroke_col: stroke_col)
    } else {
      img
    }
  }

  doc
}

// -----------------------------------------------------------------------------
// Offline-sicherer Textumfluss (reines Typst, ohne @preview/wrap-it)
// -----------------------------------------------------------------------------
#let _sm_space_fn = [ ].func()
#let _sm_parbreak_fn = parbreak().func()

#let _sm_is_space(el) = el.func() == _sm_space_fn
#let _sm_is_parbreak(el) = el.func() == _sm_parbreak_fn

// Zerlegt Text- und einfache Inline-Formatierungs-Elemente in wortweise Tokens
#let _sm_tokenize_inline(el) = {
  if el == none {
    ()
  } else if el.has("children") {
    let out = ()
    for ch in el.children {
      out += _sm_tokenize_inline(ch)
    }
    out
  } else if el.func() == text and el.has("text") {
    let parts = el.text.split(" ")
    let out = ()
    for (i, p) in parts.enumerate() {
      if i > 0 {
        out.push([ ])
      }
      if p != "" {
        out.push([#p])
      }
    }
    out
  } else if el.func() in (emph, strong, underline, strike, smallcaps) and el.has("body") {
    let f = el.func()
    _sm_tokenize_inline(el.body).map(tok => if _sm_is_space(tok) { tok } else { f(tok) })
  } else {
    (el,)
  }
}

// Zerlegt beliebigen Typst-Inhalt in Absätze (jeweils als Liste von Inline-Tokens)
#let _sm_split_paragraphs(body) = {
  let raw_items = if body.has("children") { body.children } else { (body,) }
  let paras = ()
  let cur = ()

  for item in raw_items {
    if _sm_is_parbreak(item) {
      if cur.len() > 0 {
        paras.push(cur)
        cur = ()
      }
    } else {
      cur += _sm_tokenize_inline(item)
    }
  }
  if cur.len() > 0 {
    paras.push(cur)
  }

  // Führende/abschließende Leerzeichen pro Absatz trimmen
  let cleaned = ()
  for p in paras {
    let start = 0
    let end = p.len()
    while start < end and _sm_is_space(p.at(start)) {
      start += 1
    }
    while end > start and _sm_is_space(p.at(end - 1)) {
      end -= 1
    }
    if start < end {
      cleaned.push(p.slice(start, end))
    }
  }
  cleaned
}

#let _sm_trim_tokens(toks) = {
  let start = 0
  let end = toks.len()
  while start < end and _sm_is_space(toks.at(start)) {
    start += 1
  }
  while end > start and _sm_is_space(toks.at(end - 1)) {
    end -= 1
  }
  if start < end { toks.slice(start, end) } else { () }
}

#let _sm_join_tokens(toks) = toks.join()

#let _sm_render_paras(paras) = {
  if paras.len() == 0 {
    []
  } else {
    paras.map(p => _sm_join_tokens(p)).join(parbreak())
  }
}

// Reiner Offline-Ersatz für wrap-content (kompatible Signatur zu @preview/wrap-it)
#let wrap-content(
  fig,
  body,
  align: top + left,
  column-gutter: 4.5mm,
  row-gutter: 0.35em,
) = layout(size => {
  let is_right = align.x == right
  let fig_sz = measure(fig)
  let col_gap = if type(column-gutter) == ratio {
    size.width * column-gutter
  } else if type(column-gutter) == relative {
    size.width * column-gutter.ratio + column-gutter.length.to-absolute()
  } else {
    column-gutter.to-absolute()
  }
  let row_gap = if type(row-gutter) == length {
    row-gutter.to-absolute()
  } else {
    0.35em.to-absolute()
  }
  let side_w = size.width - fig_sz.width - col_gap

  // Falls die verbleibende Textspalte zu schmal ist, sauber untereinander setzen
  if side_w < 2.2cm {
    stack(dir: ttb, spacing: row_gap, fig, body)
  } else {
    let target_h = fig_sz.height
    let full_side_h = measure(block(width: side_w, body)).height

    let render_grid(side_content) = {
      if is_right {
        grid(
          columns: (1fr, auto),
          column-gutter: col_gap,
          align: (top + left, top + right),
          side_content,
          fig,
        )
      } else {
        grid(
          columns: (auto, 1fr),
          column-gutter: col_gap,
          align: (top + left, top + left),
          fig,
          side_content,
        )
      }
    }

    if full_side_h <= target_h + row_gap {
      render_grid(body)
    } else {
      let paras = _sm_split_paragraphs(body)
      if paras.len() == 0 {
        render_grid(body)
      } else {
        let top_paras = ()
        let split_idx = -1

        for (idx, p) in paras.enumerate() {
          let cand = top_paras + (p,)
          let h = measure(block(width: side_w, _sm_render_paras(cand))).height
          if h >= target_h {
            split_idx = idx
            break
          }
          top_paras.push(p)
        }

        if split_idx < 0 {
          render_grid(body)
        } else {
          let prev_h = if top_paras.len() > 0 {
            measure(block(width: side_w, _sm_render_paras(top_paras))).height
          } else {
            0pt
          }

          // Falls die vorherigen Absätze das Bild bereits nahezu abdecken, sauber am Absatzende trennen
          if top_paras.len() > 0 and prev_h >= target_h {
            let rest_paras = paras.slice(split_idx)
            render_grid(_sm_render_paras(top_paras))
            v(row-gutter, weak: true)
            _sm_render_paras(rest_paras)
          } else {
            // Split innerhalb des Absatzes `split_idx` per Binärsuche
            let toks = paras.at(split_idx)
            let n = toks.len()

            let measure_prefix(k) = {
              let pref = _sm_trim_tokens(toks.slice(0, k))
              let combined = if top_paras.len() > 0 {
                [#_sm_render_paras(top_paras)#parbreak()#_sm_join_tokens(pref)]
              } else {
                _sm_join_tokens(pref)
              }
              measure(block(width: side_w, combined)).height
            }

            // 1. Kleinstes k finden, bei dem die Höhe >= target_h ist
            let lo = 1
            let hi = n
            while lo < hi {
              let mid = calc.quo(lo + hi, 2)
              if measure_prefix(mid) >= target_h {
                hi = mid
              } else {
                lo = mid + 1
              }
            }
            let first_k = lo
            let line_h = measure_prefix(first_k)

            // 2. Größtes k >= first_k finden, das noch auf dieselbe Zeile (Höhe <= line_h) passt
            let lo2 = first_k
            let hi2 = n
            while lo2 < hi2 {
              let mid = calc.quo(lo2 + hi2 + 1, 2)
              if measure_prefix(mid) <= line_h {
                lo2 = mid
              } else {
                hi2 = mid - 1
              }
            }
            let cut_k = lo2

            let top_part = _sm_trim_tokens(toks.slice(0, cut_k))
            let rem_part = _sm_trim_tokens(toks.slice(cut_k))
            let tail_paras = paras.slice(split_idx + 1)

            // Letzte Zeile neben dem Bild im Blocksatz sauber bis zum Rand austreiben
            let top_split_content = if rem_part.len() > 0 and par.justify {
              [#_sm_join_tokens(top_part)#linebreak(justify: true)]
            } else {
              _sm_join_tokens(top_part)
            }

            let side_content = if top_paras.len() > 0 {
              [#_sm_render_paras(top_paras)#parbreak()#top_split_content]
            } else {
              top_split_content
            }

            render_grid(side_content)

            if rem_part.len() > 0 {
              // Nahtlose Fortsetzung des unterbrochenen Absatzes ohne Erstzeileneinzug
              block(
                width: 100%,
                above: par.leading,
                below: if tail_paras.len() > 0 { par.spacing } else { 0pt },
              )[
                #set par(first-line-indent: 0pt)
                #_sm_join_tokens(rem_part)
              ]
              if tail_paras.len() > 0 {
                _sm_render_paras(tail_paras)
              }
            } else if tail_paras.len() > 0 {
              v(row_gap, weak: true)
              _sm_render_paras(tail_paras)
            }
          }
        }
      }
    }
  }
})
