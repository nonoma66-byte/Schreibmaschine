# Technischer Plan (Spec 023): TaxoLang-Notizkasten, Profil-Zettel-Editor & Kapitel-Radar

* **Basis:** [spec.md](file:///D:/Users/Sven/Dokumente/Projekte/Schreibmaschine/docs/specs/023-taxolang-notizkasten/spec.md)
* **Verfassungs-Check:**
  * Artikel 1 (Plaintext & Portabilität): 1 Zettel = 1 UTF-8-`.taxo`-Datei in `<projekt>/taxo/`; keine externen Symlinks; `.zip`-Transport inklusive.
  * Artikel 2 (100 % Offline): Null Netzwerkzugriffe.
  * Artikel 3 (Schlanker Nuitka-Kern): Keine neuen Pflichtpakete (`tomllib` ist Python-Stdlib, `PyYAML` und `PySide6` bereits Kern, `core/taxolang_engine.py` bereits vorhanden).
  * Artikel 5 (Architektur-Grenzen): `ui/taxo_card_editor.py` importiert nichts aus `plugins/`, `core.project` oder `ui.main_window`. Kern importiert niemals aus `plugins/`.
  * Artikel 6 (Plugin-API v2.1): Keine Breaking Changes an `AppContext`; vollständiges Cleanup in `ctx.on_unload(...)`; Kopplung zu `plugins/text_core.py` ausschließlich über `ctx.register_service` / `ctx.get_service`.

---

## 1. Gesamtarchitektur & Modulgrenzen

```text
SchreibmaschinePY
├── core/taxolang_engine.py          (BESTAND: PyO3 taxolang 0.2.0 + CLI-Fallback)
├── ui/taxo_card_editor.py           (NEU, ENTKOPPELT: wiederverwendbares PySide6-Widget)
│     ├── TaxoProfileSchema          (liest .profile.toml via stdlib tomllib)
│     ├── TaxoCardDocument           (verlustfreier YAML-Frontmatter + Body Parser/Serializer)
│     └── TaxoCardEditor (QWidget)   (Formular <-> Rohtext-Toggle, parent-Autocomplete, Sigil-Hilfe)
│
├── plugins/taxo_kasten.py           (NEU, Plugin-API v2.1, Kategorie "Quellen & Medien")
│     ├── TaxoRepository             (lädt/speichert taxo/, Medien-Suffix-Kopie, Migration, Glossar-Export)
│     ├── TaxoChapterRadar           (inkrementeller Abschnitts-Scanner für .dj + {% @ID %} + Schnittmenge)
│     ├── TaxoKastenService          (ctx.register_service("taxo_kasten", ...))
│     ├── TaxoKastenPanel (QWidget)  (Panel-Tab rechts: Baum/Typ/Chronologie, Filter, Mehrfachauswahl, Radar)
│     └── Dialoge                    (Zettel-Editor-Dialog / integrierte Vorschau, Sammlungs-Import, Einfüge-Format)
│
└── plugins/text_core.py             (KLEINE ERWEITERUNG in Etappe 5, rein optional)
      ├── T2/T3: Button "Als .taxo-Zettel anlegen" über ctx.get_service("taxo_kasten")
      └── T5: _discover_project_files() optional um taxo/**/*.taxo erweitern
```

### Entkopplungsgarantie für `ui/taxo_card_editor.py`
Damit *Kochmaschine* und ein eigenständiger *TaxoLang-Editor* `TaxoCardEditor` ohne Änderung importieren können:
* Erlaubte Importe in `ui/taxo_card_editor.py`: ausschließlich Python-Standardbibliothek (`tomllib`, `re`, `pathlib`, `dataclasses`, `typing`), `yaml` (`PyYAML`) und `PySide6`.
* Konfiguration über klare Datenklassen (`TaxoProfileSchema`, `TaxoCardReference(card_id, title, kind)`) und Qt-Signale (`content_changed`, `save_requested(str)`, `mode_changed(str)`).
* Keine harten Farben/Stylesheets — nutzt Qt-Palette/Theme-freundliche Standard-Widgets, damit jedes Host-Theme (Schreibmaschine, Kochmaschine, System-Theme) sauber greift.

---

## 2. Datenmodell & Dateiformate

### 2.1 Standard-Profil `taxo/.profile.toml` (Notizkasten)
Wird beim ersten Anlegen von `taxo/` erzeugt (falls noch keine `.profile.toml` vorhanden ist), voll kompatibel zu TaxoLang v0.2.0:

```toml
[profile]
name = "notizkasten"
version = "0.1.0"
spec_version = "0.2.0"
description = "SchreibmaschinePY Projekt-Notizkasten (Personen, Orte, Zeit, Glossar & Quellen)"
file_extension = ".taxo"

[taxonomy]
hierarchy_field = "parent"
multi_parent_field = "parents"
kind_field = "type"
allowed_kinds = ["Person", "Ort", "Zeit", "Glossar", "Quelle"]

[frontmatter]
required = ["title", "type"]
optional = [
  "parent",
  "parents",
  "datum",
  "zeitraum",
  "sort_key",
  "ort",
  "spur",
  "quelle",
  "in_glossary",
  "tags",
]

[sigils.names]
qualifiers = ["syn", "de", "lat", "hist", "kurz"]

[sigils.traits]
recommended = ["Rolle", "Epoche", "Status", "Herkunft", "Bezug"]
```

`TaxoProfileSchema.from_toml(path)` liest aber **jedes** TaxoLang-Profil generisch (z. B. `warenkunde` mit `kind_field = "kind"` und `required = ["kind", "lang"]` oder `biologie`), ohne Feldnamen hart zu verdrahten.

### 2.2 Kanonische IDs & Normalisierung
Einheitliche Hilfsfunktion `normalize_taxo_id(raw: str) -> str`:
1. Whitespace trimmen, Kleinschreibung (`casefold()`).
2. Umlaute optional für eine zweite Vergleichsform (`normalize_taxo_id_ascii`: `ä→ae`, `ö→oe`, `ü→ue`, `ß→ss`), damit `{% @Fuerst_Franz %}` sowohl auf `fuerst_franz.taxo` als auch auf `fürst_franz.taxo` passt.
3. Sequenzen aus Leerzeichen, `-`, `_`, `/` auf einzelnes `_` kollabieren, führende/abschließende `_` entfernen.
4. Primäre ID eines Zettels: `meta.get("id")` (falls nicht-leer) sonst `file_path.stem`, normalisiert.

### 2.3 Verlustfreier YAML-Frontmatter-Roundtrip (`TaxoCardDocument`)
* Aufbau einer `.taxo`-Datei:
  ```text
  ---
  title: Fürst Franz
  type: Person
  parent: anhalt_dessau
  datum: 1740-1817
  ---
  ~Vater Franz{syn}

  == Kurzbiografie ==
  Regierender Fürst von @anhalt_dessau.
  ```
* Beim Laden in `TaxoCardDocument.parse(text)`:
  * Trennt Frontmatter (`---\n...\n---\n`) und Body.
  * Parst Frontmatter mit `yaml.safe_load(...)` in ein geordnetes `dict[str, Any]` (`meta`).
  * Bei syntaktisch defektem YAML: setzt `yaml_error` und wechselt automatisch in den Rohtext-Modus mit klarer Warnmeldung, statt Daten zu verlieren.
* Beim Speichern aus dem Formular:
  * Aktualisiert nur die tatsächlich im Formular geänderten Felder in `meta`.
  * Unbekannte oder komplexe Felder (`dict`/`list`, z. B. `ids:`, `nutrition_per_100g:`) bleiben unangetastet in `meta` erhalten und werden beim Serialisieren (`yaml.safe_dump(..., allow_unicode=True, sort_keys=False)`) wieder vollständig herausgeschrieben.

### 2.4 Backend-Strategie (3-stufiger Fallback)
1. **Stufe 1 (bevorzugt):** `core.taxolang_engine` im Modus `"native"` (PyO3 `taxolang` 0.2.0) — schnell, null Subprozess-Overhead.
2. **Stufe 2:** `core.taxolang_engine` im Modus `"cli"` (`taxo.exe`/`taxolang.exe`).
3. **Stufe 3 (Graceful Fallback):** Wenn `get_backend_info().mode == "none"`:
   * Parsing von Frontmatter, `~`-Aliasen (`~Wort` und `~Mehr Wort{qual}`), `@`-Referenzen und einfachem `parent:`-Baum läuft über einen kompakten Pure-Python-Fallback im Repository.
   * Im Panel erscheint ein unaufdringlicher Hinweis-Banner (kein Fehler-Popup, kein Absturz).

---

## 3. Kapitel- & Abschnitts-Radar (`TaxoChapterRadar`)

### 3.1 Abschnitts-Zerlegung von `.dj`-Dateien
Für jede Manuskriptdatei (alle `.dj`-Dateien aus `project.chapters` bzw. `manuskript/*.dj` — ohne `taxo/` und ohne YAML-Frontmatter):
* Zerlegung anhand von Djot-Überschriften (`^#{1,6}\s+(.+)$` außerhalb von Fenced Code Blocks):
  * Text vor der ersten Überschrift → Abschnitt `"(Einleitung)"` (Zeile 1).
  * Jede Überschrift startet ein `SectionSlice(file_path, rel_path, heading, heading_level, start_line, end_line, start_offset, end_offset, text)`.
* Inkrementeller Cache pro Datei: Key = `(rel_path, mtime_ns, size)` (bzw. Hash bei ungespeichertem Buffer der aktuell offenen Datei).

### 3.2 Treffer-Erkennung pro Abschnitt
Für jeden Zettel `card` existieren:
* `card_id` (kanonisch + ASCII-Form)
* `terms`: `[title] + aliases` (gefiltert: Mindestlänge ≥ 2 Zeichen, Duplikate entfernt; Unterstriche in Aliasen wie `Vater_Franz` matchen auch `Vater Franz`).
* Zwei Trefferarten pro Abschnitt:
  1. **Expliziter Anker (`anchor`):** Regex `\{%[^%]*%\}` extrahiert Djot-Kommentare; darin werden `@([A-Za-z0-9ÄÖÜäöüß_\-]+)`-Tokens normalisiert und gegen `card_id` abgeglichen.
  2. **Texterwähnung (`mention`):** Vorab kompilierte, wortgrenzenbewusste Regex `(?<!\w)(?:Term1|Term2|...)(?!\w)` (case-insensitiv) über den Abschnittstext (bereinigt um Djot-Kommentare `{% ... %}`).
* Ergebnis pro Treffer: `RadarHit(card_id, file_path, rel_path, heading, start_line, hit_line, hit_offset, kind, matched_text)`.

### 3.3 Überschneidungs-Filter („Gemeinsame Auftritte“)
* Gegeben eine Menge ausgewählter Zettel-IDs `S = {id_1, id_2, ...}` (`len(S) >= 2`):
* Ein `SectionSlice` erscheint im Ergebnis genau dann, wenn für **jede** ID `cid in S` mindestens ein `RadarHit` (Anker oder Texterwähnung) in diesem Abschnitt vorliegt.
* Anzeige: gruppiert nach Kapitel → Abschnitt, mit Badge der Trefferarten (z. B. `⚓ Anker` / `📝 Erwähnung`) und Klick-Sprung direkt zur ersten Nennung bzw. Überschrift.

### 3.4 Performance & Debouncing
* Initialer Scan beim Öffnen eines Projekts mit `taxo/`: nur wenn Panel sichtbar oder Zettel ausgewählt (Lazy-Start), optional in `ctx.run_background(...)`.
* Bei `on_text_changed_debounced`: aktualisiert nur den Cache der aktuell geöffneten Datei (Debounce ≥ 600 ms).
* Bei `on_document_saved` / nach Zettel-Speichern: gezieltes Re-Indexieren nur der geänderten Datei.

---

## 4. Service-Vertrag (`taxo_kasten` ↔ `text_core`)

`plugins/taxo_kasten.py` registriert via `ctx.register_service("taxo_kasten", service)` eine kleine, stabile Python-API:

```python
class TaxoKastenService:
    def is_active_for_project(self) -> bool: ...
    def get_taxo_dir(self, create: bool = False) -> Path | None: ...
    def list_cards(self) -> list[dict[str, Any]]: ...
    def create_card_draft(
        self,
        *,
        title: str,
        kind: str = "Glossar",
        meta: dict[str, Any] | None = None,
        body: str = "",
        open_in_editor: bool = False,
    ) -> tuple[bool, str, Path | None]: ...
```

### Nutzung durch `plugins/text_core.py` (Etappe 5)
* **T2 (NER) & T3 (Zeit):** Fragt defensiv `svc = ctx.get_service("taxo_kasten")` ab. Ist `svc` vorhanden und ein Projekt offen, wird im Treffer-Kontext/Aktionsbereich *„🗂 Als .taxo-Zettel anlegen“* angeboten und delegiert an `svc.create_card_draft(...)`.
* **T5 (ProjektGedächtnis):** `_discover_project_files(root, include_taxo=True)` nimmt optional `taxo/**/*.taxo` als `is_note=True` auf (mit bereinigtem Text ohne Frontmatter-Rauschen, gesteuert über Plugin-Einstellung `t5_include_taxo`, Default `True`).

---

## 5. Etappenplan (Testbare Lieferpakete)

| Etappe | Fokus | Kern-Dateien | Eigenständig testbar über |
| :--- | :--- | :--- | :--- |
| **Etappe 1** | Fundament: `taxo/`-Repository, `.profile.toml`, ID-Logik, Panel-Grundgerüst & Sammlungs-Kopie + ZIP-Test | `plugins/taxo_kasten.py`, `tests/test_taxo_kasten_repo.py` | Unit-Tests (Repo, Baum, Kopie inkl. Bild-Suffix, ZIP-Export/Import, Fallback ohne Engine) |
| **Etappe 2** | Entkoppelter Profil-Zettel-Editor (`TaxoCardEditor`) & Integration im Plugin | `ui/taxo_card_editor.py`, `plugins/taxo_kasten.py`, `tests/test_taxo_card_editor.py` | PySide6-Widget-Tests (dynamisches Formular, Roundtrip mit unbekannten Feldern, Formular↔Rohtext-Toggle, `_loading`-Schutz) |
| **Etappe 3** | Kapitel- & Abschnitts-Radar, `{% @ID %}`-Anker, Gemeinsame Auftritte & Sprungfunktion + Djot-Einfügen | `plugins/taxo_kasten.py`, `tests/test_taxo_radar.py` | Unit- & GUI-Tests (Abschnitts-Slicing, Titel/Alias/Anker-Matching, Schnittmenge, Cursor-Sprung, Djot-Snippets) |
| **Etappe 4** | 1-Klick-Migration (`lexikon.yaml` & `zeitschiene.yaml`), Ghostwriter-Aliase & Sichten (Baum/Typ/Chronologie/Glossar) | `plugins/taxo_kasten.py`, `tests/test_taxo_migration.py` | Migrations-Tests (Verlustfreiheit, Mehrwort-`~`-Aliase, Konfliktschutz, Completer-Wörter, Chronologie) |
| **Etappe 5** | Optionale lose Anbindung an `plugins/text_core.py` (T2/T3-Zettelentwurf & T5-ProjektGedächtnis) | `plugins/text_core.py`, `plugins/taxo_kasten.py`, `tests/test_taxo_text_core_bridge.py` | Service-Bridge-Tests (mit und ohne geladenem `taxo_kasten`-Plugin) |

---

## 6. Risiken & Gegenmaßnahmen

1. **Unbekannte `.profile.toml`-Varianten (z. B. `warenkunde` mit Sub-Tabellen):**
   * *Maßnahme:* Skalarfelder & einfache Listen werden als Formular-Widgets gerendert; komplexe/verschachtelte Dict-Felder werden als schreibgeschützter Hinweis-Chip („komplexes Feld — im Rohtext bearbeiten“) geführt und beim Speichern unverändert durchgereicht.
2. **Mehrwort-Aliase in TaxoLang v0.2.0:**
   * *Maßnahme:* Beim Erzeugen/Migrieren von Aliasen mit Leerzeichen wird `~Mehrwort Alias{syn}` geschrieben (durch echten TaxoLang-0.2.0-Parsertest verifiziert).
3. **Große Manuskripte (z. B. 30+ Kapitel, 500 Seiten):**
   * *Maßnahme:* Datei-Level-Cache `(mtime_ns, size)`, kompilierte Einzel-Regex pro Zettel, debounced Update nur für das aktive Kapitel.
4. **Live-Reload des Plugins ohne Neustart:**
   * *Maßnahme:* Konsequentes Aufräumen aller `QTimer`, Event-Listener, Panel-Tabs, Commands und des Services `"taxo_kasten"` in `ctx.on_unload(...)`.
