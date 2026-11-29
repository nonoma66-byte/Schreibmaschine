from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class GlyphEntry:
    char: str
    name: str
    category: str
    keywords: str = ""


GLYPH_CATALOG: list[GlyphEntry] = [
    # --- Nordisch / Skandinavisch / Altisländisch ---
    GlyphEntry("ø", "o mit Schrägstrich (klein)", "Nordisch", "o oe daenisch norwegisch nordisch"),
    GlyphEntry("Ø", "O mit Schrägstrich (groß)", "Nordisch", "o oe daenisch norwegisch nordisch"),
    GlyphEntry("æ", "Ligatur ae (klein)", "Nordisch", "ae asche daenisch norwegisch islaendisch"),
    GlyphEntry("Æ", "Ligatur AE (groß)", "Nordisch", "ae asche daenisch norwegisch islaendisch"),
    GlyphEntry("å", "a mit Ring (klein)", "Nordisch", "a aa schwedisch norwegisch daenisch"),
    GlyphEntry("Å", "A mit Ring (groß)", "Nordisch", "a aa schwedisch norwegisch daenisch"),
    GlyphEntry("ð", "Eth (klein)", "Nordisch", "d dh eth islaendisch altenglisch"),
    GlyphEntry("Ð", "Eth (groß)", "Nordisch", "d dh eth islaendisch altenglisch"),
    GlyphEntry("þ", "Thorn (klein)", "Nordisch", "th thorn islaendisch rune"),
    GlyphEntry("Þ", "Thorn (groß)", "Nordisch", "th thorn islaendisch rune"),
    GlyphEntry("á", "a mit Akut", "Nordisch", "a akut islaendisch"),
    GlyphEntry("Á", "A mit Akut", "Nordisch", "a akut islaendisch"),
    GlyphEntry("é", "e mit Akut", "Nordisch", "e akut islaendisch franzoesisch"),
    GlyphEntry("É", "E mit Akut", "Nordisch", "e akut islaendisch franzoesisch"),
    GlyphEntry("í", "i mit Akut", "Nordisch", "i akut islaendisch"),
    GlyphEntry("Í", "I mit Akut", "Nordisch", "i akut islaendisch"),
    GlyphEntry("ó", "o mit Akut", "Nordisch", "o akut islaendisch"),
    GlyphEntry("Ó", "O mit Akut", "Nordisch", "o akut islaendisch"),
    GlyphEntry("ú", "u mit Akut", "Nordisch", "u akut islaendisch"),
    GlyphEntry("Ú", "U mit Akut", "Nordisch", "u akut islaendisch"),
    GlyphEntry("ý", "y mit Akut", "Nordisch", "y akut islaendisch"),
    GlyphEntry("Ý", "Y mit Akut", "Nordisch", "y akut islaendisch"),
    # --- Typografie & Buchsatz ---
    GlyphEntry("–", "Halbgeviertstrich (Gedankenstrich)", "Typografie", "strich bis minus en dash"),
    GlyphEntry("—", "Geviertstrich", "Typografie", "strich lang em dash"),
    GlyphEntry("…", "Auslassungspunkte", "Typografie", "punkte ellipsis"),
    GlyphEntry("„", "Anführungszeichen unten (DE)", "Typografie", "zitat gaensefuesschen"),
    GlyphEntry("“", "Anführungszeichen oben (DE)", "Typografie", "zitat gaensefuesschen"),
    GlyphEntry("‚", "Einfaches Anführungszeichen unten", "Typografie", "zitat einfach"),
    GlyphEntry("‘", "Einfaches Anführungszeichen oben", "Typografie", "zitat einfach"),
    GlyphEntry("»", "Guillemet rechts (DE öffnend)", "Typografie", "zitat buchdruck"),
    GlyphEntry("«", "Guillemet links (DE schließend)", "Typografie", "zitat buchdruck"),
    GlyphEntry("›", "Einfaches Guillemet rechts", "Typografie", "zitat buchdruck"),
    GlyphEntry("‹", "Einfaches Guillemet links", "Typografie", "zitat buchdruck"),
    GlyphEntry("§", "Paragraph", "Typografie", "recht gesetz"),
    GlyphEntry("†", "Kreuz / Gestorben", "Typografie", "dagger tod fussnote"),
    GlyphEntry("‡", "Doppelkreuz", "Typografie", "dagger fussnote"),
    GlyphEntry("·", "Mittelpunkt", "Typografie", "punkt trenner"),
    GlyphEntry("•", "Aufzählungspunkt", "Typografie", "bullet punkt"),
    GlyphEntry("°", "Gradzeichen", "Typografie", "grad temperatur winkel"),
    GlyphEntry("©", "Copyright", "Typografie", "urheberrecht"),
    GlyphEntry("™", "Trademark", "Typografie", "marke"),
    GlyphEntry("‰", "Promille", "Typografie", "prozent"),
    # --- Latein, Französisch & Europa ---
    GlyphEntry("œ", "Ligatur oe (klein)", "Latein & Europa", "oe latein franzoesisch"),
    GlyphEntry("Œ", "Ligatur OE (groß)", "Latein & Europa", "oe latein franzoesisch"),
    GlyphEntry("è", "e mit Gravis", "Latein & Europa", "e franzoesisch"),
    GlyphEntry("ê", "e mit Zirkumflex", "Latein & Europa", "e franzoesisch"),
    GlyphEntry("ë", "e mit Trema", "Latein & Europa", "e trema"),
    GlyphEntry("à", "a mit Gravis", "Latein & Europa", "a franzoesisch"),
    GlyphEntry("â", "a mit Zirkumflex", "Latein & Europa", "a franzoesisch"),
    GlyphEntry("ç", "c mit Cedille", "Latein & Europa", "c franzoesisch"),
    GlyphEntry("ñ", "n mit Tilde", "Latein & Europa", "n spanisch"),
    GlyphEntry("ā", "a mit Makron (langes a)", "Latein & Europa", "a latein makron"),
    GlyphEntry("ē", "e mit Makron (langes e)", "Latein & Europa", "e latein makron"),
    GlyphEntry("ī", "i mit Makron (langes i)", "Latein & Europa", "i latein makron"),
    GlyphEntry("ō", "o mit Makron (langes o)", "Latein & Europa", "o latein makron"),
    GlyphEntry("ū", "u mit Makron (langes u)", "Latein & Europa", "u latein makron"),
    GlyphEntry("ł", "l mit Schrägstrich", "Latein & Europa", "l polnisch"),
    GlyphEntry("š", "s mit Hatschek", "Latein & Europa", "s tschechisch"),
    GlyphEntry("č", "c mit Hatschek", "Latein & Europa", "c tschechisch"),
    GlyphEntry("ž", "z mit Hatschek", "Latein & Europa", "z tschechisch"),
    # --- Griechisch ---
    GlyphEntry("α", "Alpha (klein)", "Griechisch", "alpha a griechisch"),
    GlyphEntry("Α", "Alpha (groß)", "Griechisch", "alpha a griechisch"),
    GlyphEntry("β", "Beta (klein)", "Griechisch", "beta b griechisch"),
    GlyphEntry("Β", "Beta (groß)", "Griechisch", "beta b griechisch"),
    GlyphEntry("γ", "Gamma (klein)", "Griechisch", "gamma g griechisch"),
    GlyphEntry("Γ", "Gamma (groß)", "Griechisch", "gamma g griechisch"),
    GlyphEntry("δ", "Delta (klein)", "Griechisch", "delta d griechisch"),
    GlyphEntry("Δ", "Delta (groß)", "Griechisch", "delta d griechisch differenz"),
    GlyphEntry("ε", "Epsilon (klein)", "Griechisch", "epsilon e griechisch"),
    GlyphEntry("Ε", "Epsilon (groß)", "Griechisch", "epsilon e griechisch"),
    GlyphEntry("ζ", "Zeta (klein)", "Griechisch", "zeta z griechisch"),
    GlyphEntry("Ζ", "Zeta (groß)", "Griechisch", "zeta z griechisch"),
    GlyphEntry("η", "Eta (klein)", "Griechisch", "eta e griechisch"),
    GlyphEntry("Η", "Eta (groß)", "Griechisch", "eta e griechisch"),
    GlyphEntry("θ", "Theta (klein)", "Griechisch", "theta th griechisch"),
    GlyphEntry("Θ", "Theta (groß)", "Griechisch", "theta th griechisch"),
    GlyphEntry("ι", "Iota (klein)", "Griechisch", "iota i griechisch"),
    GlyphEntry("Ι", "Iota (groß)", "Griechisch", "iota i griechisch"),
    GlyphEntry("κ", "Kappa (klein)", "Griechisch", "kappa k griechisch"),
    GlyphEntry("Κ", "Kappa (groß)", "Griechisch", "kappa k griechisch"),
    GlyphEntry("λ", "Lambda (klein)", "Griechisch", "lambda l griechisch"),
    GlyphEntry("Λ", "Lambda (groß)", "Griechisch", "lambda l griechisch"),
    GlyphEntry("μ", "My (klein)", "Griechisch", "my mu m mikro griechisch"),
    GlyphEntry("Μ", "My (groß)", "Griechisch", "my mu m griechisch"),
    GlyphEntry("ν", "Ny (klein)", "Griechisch", "ny nu n griechisch"),
    GlyphEntry("Ν", "Ny (groß)", "Griechisch", "ny nu n griechisch"),
    GlyphEntry("ξ", "Xi (klein)", "Griechisch", "xi x griechisch"),
    GlyphEntry("Ξ", "Xi (groß)", "Griechisch", "xi x griechisch"),
    GlyphEntry("ο", "Omikron (klein)", "Griechisch", "omikron o griechisch"),
    GlyphEntry("Ο", "Omikron (groß)", "Griechisch", "omikron o griechisch"),
    GlyphEntry("π", "Pi (klein)", "Griechisch", "pi p kreiszahl griechisch"),
    GlyphEntry("Π", "Pi (groß)", "Griechisch", "pi p produkt griechisch"),
    GlyphEntry("ρ", "Rho (klein)", "Griechisch", "rho r griechisch"),
    GlyphEntry("Ρ", "Rho (groß)", "Griechisch", "rho r griechisch"),
    GlyphEntry("σ", "Sigma (klein)", "Griechisch", "sigma s griechisch"),
    GlyphEntry("ς", "Schluss-Sigma (klein)", "Griechisch", "sigma s ende griechisch"),
    GlyphEntry("Σ", "Sigma (groß)", "Griechisch", "sigma s summe griechisch"),
    GlyphEntry("τ", "Tau (klein)", "Griechisch", "tau t griechisch"),
    GlyphEntry("Τ", "Tau (groß)", "Griechisch", "tau t griechisch"),
    GlyphEntry("υ", "Ypsilon (klein)", "Griechisch", "ypsilon u y griechisch"),
    GlyphEntry("Υ", "Ypsilon (groß)", "Griechisch", "ypsilon u y griechisch"),
    GlyphEntry("φ", "Phi (klein)", "Griechisch", "phi ph f griechisch"),
    GlyphEntry("Φ", "Phi (groß)", "Griechisch", "phi ph f griechisch"),
    GlyphEntry("χ", "Chi (klein)", "Griechisch", "chi ch x griechisch"),
    GlyphEntry("Χ", "Chi (groß)", "Griechisch", "chi ch x griechisch"),
    GlyphEntry("ψ", "Psi (klein)", "Griechisch", "psi ps griechisch"),
    GlyphEntry("Ψ", "Psi (groß)", "Griechisch", "psi ps griechisch"),
    GlyphEntry("ω", "Omega (klein)", "Griechisch", "omega o griechisch"),
    GlyphEntry("Ω", "Omega (groß)", "Griechisch", "omega o ohm griechisch"),
    # --- Symbole & Maße ---
    GlyphEntry("×", "Malzeichen", "Symbole", "mal kreuz mathe"),
    GlyphEntry("÷", "Geteiltzeichen", "Symbole", "division mathe"),
    GlyphEntry("±", "Plus-Minus", "Symbole", "mathe toleranz"),
    GlyphEntry("≈", "Ungefähr gleich", "Symbole", "mathe circa"),
    GlyphEntry("≠", "Ungleich", "Symbole", "mathe"),
    GlyphEntry("½", "Einhalb", "Symbole", "bruch 1/2"),
    GlyphEntry("¼", "Ein Viertel", "Symbole", "bruch 1/4"),
    GlyphEntry("¾", "Drei Viertel", "Symbole", "bruch 3/4"),
    GlyphEntry("→", "Pfeil rechts", "Symbole", "pfeil"),
    GlyphEntry("←", "Pfeil links", "Symbole", "pfeil"),
    GlyphEntry("↔", "Doppelpfeil", "Symbole", "pfeil"),
    GlyphEntry("★", "Stern gefüllt", "Symbole", "stern"),
    GlyphEntry("☆", "Stern leer", "Symbole", "stern"),
    GlyphEntry("❧", "Fleuron / Zierblatt", "Symbole", "ornament buch schmuck"),
    # --- Historisch & Genealogie ---
    GlyphEntry("∗", "Geboren (Djot-sicheres Sternchen)", "Historisch", "geboren stern geburt genealogie historisch"),
    GlyphEntry("†", "Gestorben (Kreuz)", "Historisch", "gestorben tod kreuz dagger genealogie historisch"),
    GlyphEntry("∼", "Getauft (Djot-sichere Tilde)", "Historisch", "getauft taufe tilde genealogie historisch"),
    GlyphEntry("○", "Verlobt", "Historisch", "verlobt ring kreis genealogie historisch"),
    GlyphEntry("⚭", "Verheiratet / Vermählt", "Historisch", "verheiratet heirat ehe ringe genealogie historisch"),
    GlyphEntry("⚮", "Geschieden", "Historisch", "geschieden scheidung trennung genealogie historisch"),
    GlyphEntry("⚯", "Nichteheliche Verbindung", "Historisch", "verbindung partner genealogie historisch"),
    GlyphEntry("⚔", "Gefallen (gekreuzte Schwerter)", "Historisch", "gefallen krieg schlacht schwerter historisch"),
    GlyphEntry("□", "Begraben / Beigesetzt (klassisch)", "Historisch", "begraben beisetzung grab quadrat genealogie historisch"),
    GlyphEntry("⚰", "Begraben / Sarg (Symbol)", "Historisch", "begraben sarg tod genealogie historisch"),
]

CATEGORIES = ["Alle", "Zuletzt", "Nordisch", "Griechisch", "Historisch", "Typografie", "Latein & Europa", "Symbole"]


class _GlyphButton(QPushButton):
    hovered = Signal(object)

    def __init__(self, entry: GlyphEntry, parent=None):
        super().__init__(entry.char, parent)
        self.entry = entry
        self.setFixedSize(44, 42)
        self.setToolTip(f"{entry.name} (U+{ord(entry.char):04X})")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event):
        self.hovered.emit(self.entry)
        super().enterEvent(event)


class GlyphPickerPopup(QDialog):
    """Schnelles Glyphen- und Sonderzeichen-Popup (Strg+G) mit Suche & Favoriten."""

    glyphSelected = Signal(str)

    def __init__(self, recent_glyphs: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.recent_glyphs: list[str] = list(recent_glyphs or ["ø", "Ø", "æ", "å", "ð", "þ", "—", "…"])
        self._active_category = "Nordisch"
        self._visible_entries: list[GlyphEntry] = []
        self._cat_buttons: dict[str, QPushButton] = {}

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup)
        self.setFixedSize(570, 370)
        self._build_ui()
        #self._apply_styles()
        self._select_category("Nordisch")

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 8)
        root.setSpacing(8)

        # Suchfeld
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Glyphe suchen… (z. B. nordisch, o, thorn, strich — Enter fügt ein)")
        self.search_input.textChanged.connect(self._refresh_grid)
        root.addWidget(self.search_input)

        # Kategorie-Leiste
        cat_row = QHBoxLayout()
        cat_row.setSpacing(4)
        for cat in CATEGORIES:
            btn = QPushButton(cat)
            btn.setCheckable(True)
            btn.setObjectName("catBtn")
            btn.clicked.connect(lambda _chk=False, c=cat: self._select_category(c))
            self._cat_buttons[cat] = btn
            cat_row.addWidget(btn)
        root.addLayout(cat_row)

        # Scrollbares Raster
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(4, 4, 4, 4)
        self.grid.setSpacing(5)
        self.scroll.setWidget(self.grid_host)
        root.addWidget(self.scroll, stretch=1)

        # Info-Zeile unten
        self.info_label = QLabel("Klick oder Enter fügt das Zeichen am Cursor ein · Esc schließt")
        self.info_label.setObjectName("infoLabel")
        root.addWidget(self.info_label)

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #EFECE2;
                border: 1px solid #C8C1B4;
                border-radius: 6px;
            }
            QLineEdit {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #C8C1B4;
                border-radius: 4px;
                padding: 6px 9px;
                font-size: 12px;
            }
            QPushButton#catBtn {
                background-color: #E5DFD0;
                color: #3B3934;
                border: 1px solid #CFC7B4;
                border-radius: 4px;
                padding: 3px 6px;
                font-size: 11px;
            }
            QPushButton#catBtn:checked {
                background-color: #CFC5AE;
                color: #1A1917;
                font-weight: bold;
            }
            QScrollArea {
                background-color: #F7F4EC;
                border: 1px solid #DFD9CA;
                border-radius: 4px;
            }
            _GlyphButton {
                background-color: #EFECE2;
                color: #2B2A27;
                border: 1px solid #D8D1C2;
                border-radius: 4px;
                font-size: 18px;
            }
            _GlyphButton:hover {
                background-color: #D8CEB8;
                border-color: #B4A88E;
            }
            QLabel#infoLabel {
                color: #5C5850;
                font-size: 11px;
            }
        """)

    def _select_category(self, category: str):
        self._active_category = category
        for cat, btn in self._cat_buttons.items():
            btn.setChecked(cat == category)
        self._refresh_grid()

    def _entries_for_current_view(self) -> list[GlyphEntry]:
        query = self.search_input.text().strip().lower()
        by_char = {e.char: e for e in GLYPH_CATALOG}

        if query:
            terms = query.split()
            return [
                e
                for e in GLYPH_CATALOG
                if all(
                    t in f"{e.char} {e.name} {e.category} {e.keywords}".lower()
                    for t in terms
                )
            ]

        if self._active_category == "Alle":
            return list(GLYPH_CATALOG)

        if self._active_category == "Zuletzt":
            result: list[GlyphEntry] = []
            for ch in self.recent_glyphs:
                if ch in by_char:
                    result.append(by_char[ch])
                else:
                    result.append(GlyphEntry(ch, f"Zeichen {ch}", "Zuletzt"))
            return result

        return [e for e in GLYPH_CATALOG if e.category == self._active_category]

    def _refresh_grid(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        entries = self._entries_for_current_view()
        self._visible_entries = entries

        cols = 8
        for idx, entry in enumerate(entries):
            btn = _GlyphButton(entry)
            btn.clicked.connect(lambda _chk=False, ch=entry.char: self._emit_glyph(ch))
            btn.hovered.connect(self._show_entry_info)
            self.grid.addWidget(btn, idx // cols, idx % cols)

        # Platzhalter, damit Buttons oben links sauber anliegen
        self.grid.setRowStretch((len(entries) // cols) + 1, 1)

        if entries:
            self._show_entry_info(entries[0])
        else:
            self.info_label.setText("Keine passende Glyphe gefunden.")

    def _show_entry_info(self, entry: GlyphEntry):
        self.info_label.setText(f"  {entry.char}   —   {entry.name}  (U+{ord(entry.char):04X})")

    def _emit_glyph(self, char: str):
        if char in self.recent_glyphs:
            self.recent_glyphs.remove(char)
        self.recent_glyphs.insert(0, char)
        self.recent_glyphs = self.recent_glyphs[:24]
        self.hide()
        self.glyphSelected.emit(char)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._visible_entries:
                self._emit_glyph(self._visible_entries[0].char)
            return
        super().keyPressEvent(event)

    def popup_centered_on(self, parent_widget):
        self.search_input.clear()
        self._refresh_grid()
        top_left = parent_widget.mapToGlobal(parent_widget.rect().topLeft())
        x = top_left.x() + max(16, (parent_widget.width() - self.width()) // 2)
        y = top_left.y() + max(24, int(parent_widget.height() * 0.16))
        self.move(x, y)
        self.show()
        self.search_input.setFocus()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    picker = GlyphPickerPopup()
    picker.glyphSelected.connect(lambda ch: print(f"Ausgewählt: {ch}"))
    picker.exec()