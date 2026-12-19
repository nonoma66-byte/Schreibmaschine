# Aufgabenliste (Spec 023): TaxoLang-Notizkasten, Profil-Zettel-Editor & Kapitel-Radar

* **Basis:** [spec.md](file:///D:/Users/Sven/Dokumente/Projekte/Schreibmaschine/docs/specs/023-taxolang-notizkasten/spec.md) · [plan.md](file:///D:/Users/Sven/Dokumente/Projekte/Schreibmaschine/docs/specs/023-taxolang-notizkasten/plan.md)
* **Regel:** Jede Etappe wird einzeln umgesetzt, über gezielte `pytest`-Tests verifiziert und erst danach die nächste Etappe begonnen.

---

## Etappe 1 — Fundament: `taxo/`-Repository, `.profile.toml`, Panel-Gerüst & Sammlungs-Kopie

- [x] **1.1** Hilfsfunktionen für kanonische Zettel-IDs (`normalize_taxo_id`, `normalize_taxo_id_ascii`, `safe_taxo_filename`) und Standard-Profilvorlage `notizkasten.profile.toml` anlegen.
- [x] **1.2** `TaxoRepository` in `plugins/taxo_kasten.py` implementieren:
  - Lazy-Initialisierung von `<projekt>/taxo/` (legt Ordner + `.profile.toml` erst auf Nutzeraktion an).
  - Laden aller `.taxo`-Dateien über `core/taxolang_engine.py` (PyO3 → CLI → Pure-Python-Fallback).
  - Stammbaum-Auflösung via `taxolang_engine.build_tree(...)` (+ Pure-Python-Fallback).
  - Portables Kopieren aus externen Sammlungen inkl. zugehöriger Medien-Suffixe (`<stem>.*`) + optionalem `quelle:`-Vermerk und Kollisionsschutz.
- [x] **1.3** Grundgerüst `TaxoKastenPanel` (rechter Panel-Tab via `ctx.add_panel_tab`), `PLUGIN_META`, Commands (`ctx.add_command`), `ctx.on_unload`-Cleanup und `TaxoKastenService` (`ctx.register_service("taxo_kasten", ...)`).
- [x] **1.4** Tests (`tests/test_taxo_kasten_repo.py`):
  - Projekt ohne `taxo/` bleibt unverändert.
  - Laden/Baum/Fallback bei simuliertem `mode="none"`.
  - Sammlungs-Kopie inkl. Bild-Suffixe bleibt nach Löschen des Quellordners intakt.
  - Regressionstest für `core.project.export_project_zip` / `import_project_zip` mit `taxo/`-Ordner.

---

## Etappe 2 — Entkoppelter Profil-Zettel-Editor (`ui/taxo_card_editor.py`)

- [x] **2.1** `TaxoProfileSchema` implementieren (`tomllib`-Parser für `[profile]`, `[taxonomy]`, `[frontmatter]`, `[sigils.*]`, kompatibel zu `notizkasten`, `warenkunde`, `biologie`).
- [x] **2.2** `TaxoCardDocument` implementieren: verlustfreier Frontmatter-/Body-Parser & Serializer (erhält unbekannte/verschachtelte YAML-Felder, behandelt defektes YAML sicher).
- [x] **2.3** `TaxoCardEditor(QWidget)` in `ui/taxo_card_editor.py` umsetzen (streng ohne Kern-/Plugin-Abhängigkeiten):
  - Dynamisches Kopf-Formular: Pflichtfelder oben (Dropdown bei `allowed_kinds`), optionale Felder im einklappbaren Bereich (*„▸ Weitere Felder“*).
  - `parent:` / `parents:` Autocomplete/Auswahl aus übergebenen `known_cards`.
  - `+ Feld`-Button für freie YAML-Zusatzfelder.
  - Fließtext-Editor mit Sigil-Einfüge-/Vervollständigungshilfe (`@`, `~`, `#`, `&`).
  - Verlustfreier Formular ↔ Rohtext-Umschalter + `_loading`-Guard gegen Signal-Schleifen.
- [x] **2.4** `TaxoCardEditor` in `plugins/taxo_kasten.py` verdrahten (Zettel anlegen, bearbeiten, speichern, Dateiname/ID optional umbenennen).
- [x] **2.5** Tests (`tests/test_taxo_card_editor.py`):
  - Profil-Parsing (`notizkasten` & `warenkunde`).
  - Formular ↔ Rohtext Roundtrip inkl. Erhalt unbekannter/verschachtelter YAML-Felder.
  - `_loading`-Flag feuert keine ungewollten Save-Signale.
  - Import-Isolationstest (keine Importe aus `plugins`, `core.project`, `ui.main_window`).

---

## Etappe 3 — Kapitel- & Abschnitts-Radar, Gemeinsame Auftritte & Djot-Einfügen

- [x] **3.1** `TaxoChapterRadar` in `plugins/taxo_kasten.py` implementieren:
  - `.dj`-Überschriften-Slicer (`#`–`######`, Code-Blöcke & Frontmatter ignoriert) mit `(mtime_ns, size)`-Cache.
  - Treffer-Matching über Zetteltitel, `~`-Synonyme (inkl. `_` ↔ Leerzeichen) und unsichtbare Djot-Anker `{% @ID %}`.
  - Schnittmengen-Abfrage (`find_co_occurrences(card_ids)`) für 2+ ausgewählte Zettel.
- [x] **3.2** Radar-UI im `TaxoKastenPanel` anbinden:
  - Einzelauswahl → alle Kapitel/Abschnitte des Zettels.
  - Mehrfachauswahl → Modus *„Gemeinsame Auftritte“* mit gemeinsamer Abschnittsliste.
  - Klick auf Fundstelle öffnet `.dj`-Datei im Haupteditor und springt exakt zur Überschrift/Trefferzeile.
  - Debounced Update bei `on_text_changed_debounced` (≥ 600 ms) & `on_document_saved`.
- [x] **3.3** Aktion *„Ins Manuskript einfügen“* (Auswahl: kompakter Steckbrief, Glossareintrag oder unsichtbarer Anker `{% @ID %}`).
- [x] **3.4** Tests (`tests/test_taxo_radar.py`):
  - Titel-, Synonym- (`~Vater Franz{syn}`) und Anker-Matching (`{% @Fuerst_Franz %}`).
  - Schnittmengen-Filter für 2 und 3 Zettel (positive & negative Fälle).
  - Formatierte Djot-Ausgabe für *Ins Manuskript einfügen*.

---

## Etappe 4 — 1-Klick-Migration, Ghostwriter-Aliase & Sichten

- [x] **4.1** 1-Klick-Migration *„Aus Lexikon & Zeitschiene übernehmen“*:
  - Konvertierung `lexikon.yaml` (`ProjectLexicon`) → `.taxo`-Zettel (inkl. Mehrwort-`~`-Aliase, Kategorie, Beschreibung, Notizen, `in_glossary`).
  - Konvertierung `zeitschiene.yaml` (`ProjectTimeline`) → `.taxo`-Zettel (`type: Zeit`, `datum`, `sort_key`, `spur`, `ort`, `quelle`, `kapitel`, `@`-Figurenverweise).
  - Konfliktbehandlung ohne Überschreiben bestehender Zettel; Original-`.yaml`-Dateien bleiben unberührt.
- [x] **4.2** Sichten im Panel: Umschalter **Baum** / **Kategorie** / **Chronologie** (`sort_key:` / `datum:` / `zeitraum:`) + optionaler **Glossar-Export** (`glossar.dj`).
- [x] **4.3** Ghostwriter-/Completer-Anbindung über `ctx.add_completer_words(...)` (Titel + `~`-Synonyme aus `taxo/`, aktualisiert beim Projektladen und nach Zetteländerungen).
- [x] **4.4** Tests (`tests/test_taxo_migration.py`):
  - Verlustfreie Migration von `lexikon.yaml` + `zeitschiene.yaml` (inkl. Prüfung, dass Originale unverändert sind).
  - Korrekte `~`-Alias-Syntax (verifiziert gegen `taxolang_engine.parse_file`).
  - Chronologische Sortierung & Completer-Wortextraktion.

---

## Etappe 5 — Optionale Anbindung an `plugins/text_core.py` (T2/T3/T5)

- [x] **5.1** In `plugins/text_core.py` (T2/T3-Ergebnisaktionen): optionale Aktion *„🗂 Als .taxo-Zettel anlegen“*, wenn `ctx.get_service("taxo_kasten")` verfügbar ist (delegiert an `create_card_draft(...)`).
- [x] **5.2** In `plugins/text_core.py` (T5 ProjektGedächtnis): `_discover_project_files()` optional um `taxo/**/*.taxo` als Notiz-Dokumente erweitern (mit sauberer Frontmatter-/Sigil-Aufbereitung und Einstellung `t5_include_taxo`).
- [x] **5.3** Tests (`tests/test_taxo_text_core_bridge.py`):
  - T2/T3-Übergabe über den Service erzeugt validen `.taxo`-Zettel.
  - T5 findet Inhalte aus `taxo/*.taxo` im ProjektGedächtnis.
  - `text_core` startet und arbeitet fehlerfrei, wenn `taxo_kasten` nicht geladen ist (und umgekehrt).
