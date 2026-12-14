// =============================================================================
// SchreibmaschinePY — Modulare Feinsatz- & Typografie-Bausteine
// Ablage: assets/templates/feinsatz.typ
// Wird von plugins/feinsatz.py automatisch über ExportOptions.typst_imports
// eingebunden und funktioniert mit jeder Typst-Vorlage (Buch, Jahrbuch, Brief).
// =============================================================================

#let _fs_sperren_tracking = float(sys.inputs.at("feinsatz_sperren_tracking", default: "0.12")) * 1em
#let _fs_sperren_spacing = float(sys.inputs.at("feinsatz_sperren_spacing", default: "140")) * 1%
#let _fs_versalien_scale = float(sys.inputs.at("feinsatz_versalien_scale", default: "0.92")) * 1em
#let _fs_versalien_tracking = float(sys.inputs.at("feinsatz_versalien_tracking", default: "0.06")) * 1em
#let _fs_kap_tracking = float(sys.inputs.at("feinsatz_kap_tracking", default: "0.05")) * 1em
#let _fs_eng_tracking = float(sys.inputs.at("feinsatz_eng_tracking", default: "-0.015")) * 1em
#let _fs_leerzeile = float(sys.inputs.at("feinsatz_leerzeile", default: "1.0")) * 1em
#let _fs_block_gap = float(sys.inputs.at("feinsatz_block_gap", default: "0.9")) * 1em

// --- Inline-Auszeichnungen ---

// Klassischer Sperrsatz ohne Ligaturen und mit leicht erhöhtem Wortabstand
#let sperren(body) = text(
  tracking: _fs_sperren_tracking,
  spacing: _fs_sperren_spacing,
  ligatures: false,
  body,
)

// Leicht verkleinerte, spationierte Versalien (z. B. für Abkürzungen wie DIN, ISBN, LASA)
#let versalien(body) = text(
  size: _fs_versalien_scale,
  tracking: _fs_versalien_tracking,
  upper(body),
)

// Spationierte Kapitälchen (z. B. für Personennamen oder Rubriken)
#let kapitaelchen(body) = text(
  tracking: _fs_kap_tracking,
  smallcaps(body),
)

// Geschützte Inline-Box gegen Zeilenumbruch (Signaturen, Namenskürzel, Daten)
#let kein_umbruch(body) = box(body)

// Minimal engerer Satz (unauffälliger Mikroschubs gegen einzelne Hurenkind-Zeilen)
#let eng(body) = {
  set text(tracking: _fs_eng_tracking)
  body
}

// Sauberes Unterstreichen im Fließtext (strikt getrennt von Lektorats-{+Einfügen+})
#let unterstrichen(body) = underline(body)

// --- Block-Auszeichnungen ---

// Verhindert Seitenumbruch innerhalb des Blocks (z. B. kurzes Gedicht, Signaturblock)
#let zusammenhalten(body) = block(
  breakable: false,
  width: 100%,
  above: 0.62em,
  below: 0.62em,
  body,
)

// Absatz / Block ohne Erstzeileneinzug (wie \noindent in LaTeX)
#let kein_einzug(body) = {
  set par(first-line-indent: 0pt)
  body
}

// Manuelle Ausrichtung trotz globalem Blocksatz (mit sauberem vertikalem Abstand)
#let ausrichten_rechts(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[
  #align(right)[
    #set par(justify: false, first-line-indent: 0pt)
    #body
  ]
]

#let ausrichten_zentriert(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[
  #align(center)[
    #set par(justify: false, first-line-indent: 0pt)
    #body
  ]
]

#let ausrichten_links(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[
  #align(left)[
    #set par(justify: false, first-line-indent: 0pt)
    #body
  ]
]

// --- Vers-, Gedicht- & Struktur-/Abstands-Blöcke ---

#let vers(body) = block(
  width: 100%,
  above: _fs_block_gap,
  below: _fs_block_gap,
  inset: (left: 1.4em),
)[
  #set par(justify: false, first-line-indent: 0pt, leading: 0.58em, spacing: 0.9em)
  #body
]

#let vers_zentriert(body) = block(
  width: 100%,
  above: _fs_block_gap,
  below: _fs_block_gap,
)[
  #align(center)[
    #set par(justify: false, first-line-indent: 0pt, leading: 0.58em, spacing: 0.9em)
    #body
  ]
]

#let leerzeile(hoehe: auto) = {
  v(if hoehe == auto { _fs_leerzeile } else { hoehe })
}

#let halbe_leerzeile() = {
  v(_fs_leerzeile * 0.5)
}

#let seitenumbruch() = {
  pagebreak(weak: true)
}

#let rechte_seite() = {
  [#metadata("before") <jb-before-rechts>]
  pagebreak(to: "odd", weak: true)
  [#metadata("after") <jb-after-rechts>]
}
