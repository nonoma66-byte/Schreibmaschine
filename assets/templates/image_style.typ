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