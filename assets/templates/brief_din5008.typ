// SchreibmaschinePY — Geschäftsbrief & Privatbrief nach DIN 5008 (Form B)

#let sender_name = sys.inputs.at("sender_name", default: "Max Mustermann")
#let sender_address = sys.inputs.at("sender_address", default: "Musterstraße 1 · 06844 Dessau-Roßlau")
#let sender_contact = sys.inputs.at("sender_contact", default: "")
#let recipient = sys.inputs.at("recipient", default: "Empfänger\nMusterstraße 2\n12345 Musterstadt")
#let subject = sys.inputs.at("subject", default: "Betreff")
#let letter_date = sys.inputs.at("date", default: datetime.today().display("[day].[month].[year]"))
#let reference = sys.inputs.at("reference", default: "")
#let footer_text = sys.inputs.at("footer", default: "")
#let logo_file = sys.inputs.at("logo", default: "")
#let font_size = float(sys.inputs.at("font_size", default: "10.5")) * 1pt
#let doc_lang = sys.inputs.at("lang", default: "de")
#let show_marks = sys.inputs.at("fold_marks", default: "true") == "true"

#import "table_style.typ": apply-table-style
#show: apply-table-style
#import "image_style.typ": apply-image-style, no-frame
#show: doc => apply-image-style(doc, default_frame: true)

#set page(
  paper: "a4",
  margin: (left: 25mm, right: 20mm, top: 20mm, bottom: 22mm),
  // Falz- und Lochmarken nach DIN 5008 Form B (nur Seite 1)
  background: context {
    if show_marks and counter(page).get().first() == 1 {
      place(top + left, dx: 4mm, dy: 105mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
      place(top + left, dx: 4mm, dy: 148.5mm, line(length: 6mm, stroke: 0.5pt + luma(100)))
      place(top + left, dx: 4mm, dy: 210mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
    }
  },
  footer: context {
    let page_num = counter(page).get().first()
    let page_total = counter(page).final().first()
    set text(size: 8pt, fill: luma(100))
    line(length: 100%, stroke: 0.4pt + luma(190))
    v(2pt)
    grid(
      columns: (1fr, auto),
      align: (left, right),
      footer_text,
      if page_total > 1 [Seite #page_num von #page_total] else [],
    )
  },
)

#set text(
  font: ("Libertinus Sans", "Calibri", "Arial", "Segoe UI Symbol"),
  size: font_size,
  lang: doc_lang,
  hyphenate: true,
)

// Verhindert TeX-Ligaturen (!‘ -> ¡ und ?‘ -> ¿)
#show "!": it => it + sym.wj
#show "?": it => it + sym.wj

// Kursiv-Ausgleich nach schließenden Anführungszeichen & nicht-umbruchfähiger Haarspalt vor Fußnoten
#show emph: it => {
  show regex("[“”‘’»«]"): q => q + sym.wj + box(width: 0.13em)
  it
}
#show footnote: it => sym.wj + box(width: 0.10em) + sym.wj + text(style: "normal", it)

#set par(justify: false, leading: 0.62em)

// --- Briefkopf (oberer Bereich bis 45 mm ab Blattkante -> 25 mm ab oberem Rand) ---
#block(height: 24mm, width: 100%)[
  #grid(
    columns: (1fr, auto),
    align: (left + top, right + top),
    [
      #text(size: 13pt, weight: "bold", sender_name) \
      #text(size: 8.5pt, fill: luma(90), sender_address)
    ],
    if logo_file != "" {
      no-frame(image(logo_file, height: 18mm, fit: "contain"))
    } else [],
  )
]

// --- Adressfeld (DIN 5008 Form B: 45–85 mm) & Informationsblock rechts ---
#block(height: 45mm, width: 100%)[
  #grid(
    columns: (85mm, 15mm, 1fr),
    align: (left + top, left, left + top),
    [
      // Rücksendezeile
      #text(size: 7pt, fill: luma(90), underline(offset: 2pt, [#sender_name · #sender_address]))
      #v(4mm)
      // Empfängeranschrift
      #text(size: 10pt, recipient)
    ],
    [],
    [
      #set text(size: 8.5pt, fill: luma(60))
      #if reference != "" [
        *Aktenzeichen:* \
        #reference
        #v(3mm)
      ]
      #if sender_contact != "" [
        *Kontakt:* \
        #sender_contact
        #v(3mm)
      ]
      *Datum:* \
      #letter_date
    ],
  )
]

#v(8mm)

// --- Betreffzeile ---
#if subject != "" {
  text(size: 11pt, weight: "bold", subject)
  v(7mm)
}

// --- Eigentlicher Brieftext (aus Djot konvertiert) ---
#include "content.typ"