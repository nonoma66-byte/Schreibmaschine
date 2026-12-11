# SPEC-Entwurf: Hybrid-Editor & `jotdown`-Integration (SchreibmaschinePY)

## 1. Architektur-Basis: `jotdown` (Rust-Core via PyO3 / maturin)
Ziel ist ein „sanftes WYSIWYG“ auf Basis von `QPlainTextEdit`: Die Datei bleibt zu 100 % reines Djot (Single Source of Truth), die Syntax tritt jedoch für ungeübte Nutzer optisch in den Hintergrund.

* **Exakte Source-Spans (`OffsetIter`):** Liefert Zeichen-Offsets für alle Inline-, Block- und Raw-Elemente über das gesamte Dokument (kein zeilenweiser Regex-Tunnelblick mehr).
* **Kontext-Abfrage (Container-Stack):** Ermittelt an der aktuellen Cursor-Position alle umschließenden Blöcke (z. B. `Div {.center}`, `Quote`, `RawBlock =typst`).
* **Steuerung für UI & Lineal:**
  * **Smart-Toggle:** Buttons auf dem Lineal (Fett, Kursiv, Ausrichtung) leuchten aktiv und entfernen bestehende Formatierungen/Blöcke sauber, statt sie doppelt zu verschachteln.
  * **Ausgangs-Hilfe:** Doppeltes `Enter` am Blockende setzt den Cursor automatisch hinter das schließende `:::`.
  * **Quelltext-Schalter:** Ein Klick blendet alle Kapseln/Abdimmungen aus und zeigt wieder reines Djot.

---

## 2. Element-Matrix (Darstellung & Interaktion)

| Kategorie | Element / Syntax | Darstellung im Editor | Interaktion & Verhalten |
| :--- | :--- | :--- | :--- |
| **Inline-Stile** | Fett (`*`), Kursiv (`_`), Überschriften (`#`) | Formatierte Optik; Syntax-Zeichen außerhalb der Cursor-Zeile stark abgedimmt (Concealing) | Lineal-Buttons & Shortcuts mit echtem Toggle; Zeichen erscheinen beim Hineinklicken |
| **Text-Container** | Rechts / Links / Zentriert (`::: {.center}`) | Text bleibt lesbar (optional ausgerichtet); `:::` abgedimmt + vertikale Randlinie | Aktiver Lineal-Button; erneuter Klick hebt Block auf, anderer Ausrichtungs-Klick tauscht Klasse |
| **Text-Container** | Zitate, Kästen, Infoboxen, Mehrspaltig | Dezenter linker Balken / leichte Tönung + kleines Rand-Label | Doppelklick auf Rand wechselt Box-Typ; doppeltes `Enter` verlässt Block |
| **Block-Kapseln** | Typst-Tabelle (```` ```=typst ````) | Per `QTextBlock.setVisible(False)` auf 1 umrandete Zeile geklappt (`⊞ Tabelle · 4×12`) | Hover: Mini-Vorschau · Doppelklick / `Strg+Shift+T`: Öffnet Tabelleneditor · Metadaten via Kommentarzeile (`// @table: ...`) |
| **Block-Kapseln** | Bild & Reihenbild | 1-Zeilen-Kapsel über volle Breite (`🖼 Bild` / `🎞 Reihenbild: 3`) | Hover: Thumbnail(s) · Doppelklick: Öffnet Bild-/Reihenbild-Dialog |
| **Block-Kapseln** | YAML-Frontmatter & Kommentare (`{% ... %}`) | Eingeklappte Kopf-Leiste (`⚙ Dokument-Einstellungen`) bzw. Notiz-Optik | Doppelklick auf Frontmatter öffnet Formular-Dialog für Titel, Autor, Vorlage |
| **Block-Kapseln** | Sonstige Raw-Blöcke (`=typst` / `=latex`) | Generische Kapsel (`</> Satz-Anweisung`) | Doppelklick klappt auf oder öffnet kleinen Code-Dialog |
| **Layout-Trenner** | `\vfill`, Extra / Halbe Leerzeile, Seitenumbruch | Schmales, volles Band (`── ↕ Flexibler Abstand ──`, `┄┄ + ½ Leerzeile ┄┄`, `══ Seitenumbruch ══`) | Über Lineal/Menü einfügbar; atomares Löschen |
| **Inline-Füller** | `\hfill`, `\dotfill` | Kompakter Inline-Chip in der Zeile (`[ →→→ ]`, `[ ····· ]`) außerhalb des Cursors | Über Lineal/Rechtsklick einfügbar; ein `Backspace` entfernt den kompletten Befehl |

---

## 3. Technische Leitplanken (`QPlainTextEdit`)
1. **Atomares Löschen:** `Backspace`/`Entf` an einer eingeklappten Kapsel markiert oder entfernt immer den gesamten Block-Span (verhindert defekte Tabellen-/Blockreste).
2. **Cursor-Navigation:** Pfeiltasten (`Hoch`/`Runter`) überspringen unsichtbare (`setVisible(False)`) Blockzeilen in einem Schritt.
3. **Verlustfreies Clipboard:** `Strg+C` / `Strg+V` über Kapseln hinweg kopiert immer den echten Djot-Quelltext.
