# Plan 016 — Bildreihen-Layoutmodi (`::: bildreihe`)

## Betroffene Dateien
1. `assets/templates/jahrbuch_bausteine.typ`
   * Erweiterung der Typst-Funktion `#bildreihe(...)` um die optionalen Parameter:
     * `modus: "klassisch"` (`"klassisch"` | `"proportional"` | `"einpassen"` | `"kacheln"`)
     * `ausrichtung: bottom` (`bottom` | `horizon` | `top`)
     * `spalten: auto` (`auto` oder Ganzzahl >= 1)
     * `zeilenabstand: 4.5mm`
   * Saubere Messung des echten Bild-Seitenverhältnisses sowie der aktiven Rahmenzugabe `f_extra` per `layout(avail => ...)` und `measure(image(pfad, height: 1000pt))`:
     * `f_extra = calc.max(0pt, probe.height - 1000pt)`
     * `aspect = calc.max(1pt, probe.width - f_extra) / 1000pt`
   * Zeilenweise Zerlegung über `spalten` (Chunks) und `stack(dir: ttb, spacing: zeilenabstand, ...)`.
   * Fortlaufende Teilbuchstaben `(a)`–`(z)` über `str.from-unicode(97 + i)`.
2. `plugins/bilder.py`
   * `_parse_bildreihe`: Parsen von `modus`, `ausrichtung`, `abstand`, `spalten` (inkl. toleranter Aliase und sicherer Defaults).
   * `_convert_bildreihe_typst`: Ausgabe der Parameter im `#bildreihe(...)`-Aufruf (nur bei Abweichung vom Default bzw. explizit sauber formatiert).
   * `_convert_bildreihe_fallback` & `_HTML_BILDLAYOUT_CSS`: Unterstützung für Kachel-Crop, vertikale Ausrichtung und Grid-Spalten in HTML/ePub.
   * `ImageInsertDialog`:
     * Neue Steuerelemente im Reiter „Bildreihe“: `row_mode_combo`, `row_valign_combo` (automatisch aktiv nur bei `einpassen`), `row_gap_combo`, `row_cols_combo`.
     * Persistenz der neuen Defaults in der Plugin-Konfiguration (`row_mode`, `row_valign`, `row_gap`, `row_cols`).
     * `_prefill_from_row_djot()` (geschützt durch `_loading`-Flag) für nahtloses Bearbeiten bestehender `::: bildreihe`-Kapseln.

## Verifikation
* Kompilierung eines echten Typst-Testdokuments (`typst compile`) mit generierten Testbildern (Hochformat 2:3, Querformat 16:9, Quadrat 1:1) über alle 4 Modi, alle 3 Ausrichtungen, `spalten: 2`, `rahmen: true` und `rahmen: false` ohne Warnungen oder Layout-Überläufe.
* Python-Unit-Prüfung für `_parse_bildreihe`, `_convert_bildreihe_typst`, `_convert_bildreihe_fallback`, `_build_row_djot` und Round-Trip-Vorbefüllung im Dialog.
