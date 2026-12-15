// =============================================================================
// SchreibmaschinePY — Formel-Bausteine (Nummerierte Gleichungen & Legenden)
// Ablage: assets/templates/formel_style.typ
// Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden.
// =============================================================================

#let _sm_find_eq_body(el) = {
  if el == none {
    none
  } else if el.func() == math.equation {
    el.body
  } else if el.has("children") {
    let found = none
    for ch in el.children {
      let r = _sm_find_eq_body(ch)
      if r != none {
        found = r
        break
      }
    }
    found
  } else {
    none
  }
}

#let sm_formel(
  body,
  nummeriert: true,
  beschriftung: none,
  label_name: none,
  supplement: [Gl.],
) = {
  let eq_num = if nummeriert { "(1)" } else { none }
  let eq_inner = _sm_find_eq_body(body)
  let rendered_eq = if eq_inner != none {
    let eq = math.equation(
      block: true,
      numbering: eq_num,
      supplement: supplement,
      eq_inner,
    )
    if label_name != none and label_name != "" [#eq#label(label_name)] else [#eq]
  } else {
    block(width: 100%)[
      #set math.equation(numbering: eq_num, supplement: supplement)
      #body
    ]
  }

  block(width: 100%, breakable: false, above: 0.75em, below: 0.75em)[
    #rendered_eq
    #if beschriftung != none and beschriftung != "" [
      #v(0.2em)
      #align(center)[
        #set text(size: 0.86em, style: "italic")
        #set par(first-line-indent: 0pt, justify: false, leading: 0.5em)
        #beschriftung
      ]
    ]
  ]
}
