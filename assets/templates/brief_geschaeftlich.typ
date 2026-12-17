// SchreibmaschinePY — Geschäftsbrief (DIN 5008 Form B) mit durchgehender rechter Info-Spalte

#let sender_name = sys.inputs.at("sender_name", default: "Max Mustermann")
#let sender_address = sys.inputs.at("sender_address", default: "Musterstraße 1")
#let sender_city = sys.inputs.at("sender_city", default: "06844 Dessau-Roßlau")
#let sender_country = sys.inputs.at("sender_country", default: "")
#let sender_contact = sys.inputs.at("sender_contact", default: "")

#let rec_name = sys.inputs.at("recipient_name", default: "")
#let rec_street = sys.inputs.at("recipient_street", default: "")
#let rec_city = sys.inputs.at("recipient_city", default: "")
#let rec_country = sys.inputs.at("recipient_country", default: "")
#let rec_fallback = sys.inputs.at("recipient", default: "")

#let subject = sys.inputs.at("subject", default: "Betreff")
#let letter_date = sys.inputs.at("date", default: datetime.today().display("[day].[month].[year]"))
#let reference = sys.inputs.at("reference", default: "")
#let logo_file = sys.inputs.at("logo", default: "")

#let footer_cols = int(sys.inputs.at("footer_cols", default: "1"))
#let footer_1 = sys.inputs.at("footer_1", default: sys.inputs.at("footer", default: ""))
#let footer_2 = sys.inputs.at("footer_2", default: "")
#let footer_3 = sys.inputs.at("footer_3", default: "")

#let font_size = float(sys.inputs.at("font_size", default: "10.5")) * 1pt
#let doc_lang = sys.inputs.at("lang", default: "de")
#let show_marks = sys.inputs.at("fold_marks", default: "true") == "true"

#let sender_line = (sender_name, sender_address, sender_city, sender_country).filter(s => s != "").join(" · ")

#import "table_style.typ": apply-table-style
#show: apply-table-style
#import "image_style.typ": apply-image-style, no-frame
#show: doc => apply-image-style(doc, default_frame: true)

#set page(
  paper: "a4",
  // Rechter Rand reserviert Platz für die durchgehende Info-Spalte (55 mm)
  margin: (left: 25mm, right: 65mm, top: 20mm, bottom: 32mm),
  background: context {
    let page_num = counter(page).get().first()

    // Falz- und Lochmarken (nur Seite 1)
    if show_marks and page_num == 1 {
      place(top + left, dx: 4mm, dy: 105mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
      place(top + left, dx: 4mm, dy: 148.5mm, line(length: 6mm, stroke: 0.5pt + luma(100)))
      place(top + left, dx: 4mm, dy: 210mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
    }

    // Durchgehende rechte Info-Spalte bis knapp über die Fußzeile (y: 15 mm bis 262 mm)
    place(
      top + right,
      dx: -12mm,
      dy: 15mm,
      box(
        width: 46mm,
        height: 247mm,
        inset: (left: 5mm, top: 2mm, right: 2mm, bottom: 2mm),
        stroke: (left: 0.6pt + luma(200)),
      )[
        #set text(size: 8.5pt, fill: luma(60))
        #set par(leading: 0.55em)
        #if page_num == 1 [
          #if logo_file != "" {
            no-frame(image(logo_file, width: 38mm, fit: "contain"))
            v(6mm)
          }
          #text(size: 10pt, weight: "bold", fill: luma(30), sender_name) \
          #if sender_address != "" [#sender_address \ ]
          #if sender_city != "" [#sender_city \ ]
          #if sender_country != "" [#sender_country \ ]
          #v(5mm)
          #if sender_contact != "" [
            *Kontakt* \
            #sender_contact
            #v(5mm)
          ]
          #if reference != "" [
            *Geschäftszeichen* \
            #reference
            #v(5mm)
          ]
          *Datum* \
          #letter_date
        ] else [
          #text(size: 8pt, fill: luma(110))[
            #sender_name \
            #letter_date
          ]
        ]
      ]
    )
  },
  footer: context {
    let page_num = counter(page).get().first()
    let page_total = counter(page).final().first()
    set text(size: 7.5pt, fill: luma(100))
    // Fußzeile über die volle Blattbreite (inkl. Bereich unter der Seitenleiste)
    pad(right: -53mm)[
      #line(length: 100%, stroke: 0.4pt + luma(190))
      #v(2.5pt)
      #if footer_cols == 3 [
        #grid(columns: (1fr, 1fr, 1fr), column-gutter: 6mm, footer_1, footer_2, footer_3)
      ] else if footer_cols == 2 [
        #grid(columns: (1fr, 1fr), column-gutter: 8mm, footer_1, footer_2)
      ] else [
        #grid(
          columns: (1fr, auto),
          align: (left, right),
          footer_1,
          if page_total > 1 [Seite #page_num von #page_total] else [],
        )
      ]
    ]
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

// --- Adressfeld (DIN 5008 Form B: beginnt ab 45 mm von oben -> 25 mm ab oberem Rand) ---
#v(22mm)
#block(height: 42mm, width: 85mm)[
  #text(size: 7pt, fill: luma(90), underline(offset: 2pt, sender_line))
  #v(4mm)
  #set text(size: 10pt)
  #if rec_name != "" or rec_street != "" or rec_city != "" [
    #if rec_name != "" [#rec_name \ ]
    #if rec_street != "" [#rec_street \ ]
    #if rec_city != "" [#rec_city \ ]
    #if rec_country != "" [#upper(rec_country)]
  ] else [
    #rec_fallback
  ]
]

#v(8mm)

// --- Betreffzeile ---
#if subject != "" {
  text(size: 11pt, weight: "bold", subject)
  v(7mm)
}

// --- Brieftext aus Djot ---
#include "content.typ"