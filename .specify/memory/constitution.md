# Projekt-Verfassung (Constitution): SchreibmaschinePY

Diese Verfassung legt die unveränderlichen Architektur- und Qualitätsprinzipien für **SchreibmaschinePY** (sowie den geplanten Büro-/Post-Modus `BriefmaschinePY`) fest. Jede `spec.md`, `plan.md` und Code-Änderung muss gegen diese Prinzipien geprüft werden.

---

## Artikel 1 — Plaintext-First & Portabilität
* **Keine proprietären Datenbanken:** Alle Nutzerinhalte, Projektstrukturen, Metadaten, Lexika, Zeitschienen und Literaturangaben liegen ausschließlich in offenen, menschenlesbaren Plaintext-Dateien (`.dj`, `.yaml`, `.bib`, `.json`).
* **Sauberes Manuskript:** Optische Hilfen im Editor (z. B. Normseiten-Trenner, Fokus-Dimmung, Highlighting) dürfen niemals Text-Müll in die `.dj`-Datei schreiben.
* **Native Djot-Syntax:** Im Manuskript wird sauberes Djot verwendet — kein roher HTML-, CSS- oder Typst-Code als Normalfall im Fließtext.
* **Relative Projektpfade:** Projektdateien (`projekt.yaml`, Bilder, `literatur.bib`, projektspezifische `.csl`) verwenden relative Pfade, damit ein Projektordner jederzeit portabel und versionierbar bleibt.

## Artikel 2 — 100 % Offline-Fähigkeit & Datenschutz
* **Lokaler Kern:** Schreiben, Organisieren, Lektorieren und Exportieren müssen vollständig offline, ohne Cloud-Zwang, ohne Telemetrie und ohne Abo funktionieren.
* **Defensives Online-Verhalten:** Optionale Netz-Funktionen (z. B. `url_to_bib.py`, Online-Bild-Caching vor dem Typst-Lauf, Ressourcen-Downloader) müssen Fehler und fehlende Internetverbindung sauber abfangen und dürfen den Schreib- oder Export-Workflow niemals blockieren.

## Artikel 3 — Schlanker Nuitka-Kern & Sidecar-Prinzip
* **Minimale Kern-Abhängigkeiten:** Der mit Nuitka (`--standalone`) kompilierte Kern darf ausschließlich auf die Python-Standardbibliothek, die fest gebündelten Basis-Pakete (`PySide6`, `PyYAML`, `spylls`, `Jinja2` für Import-Templates) sowie die eigenen lokalen Rust/PyO3-Module `djot_core` (Parser auf Basis von `jotdown`), optional `taxolang` (aus dem Geschwisterprojekt TaxoLang) und optional `audio_core` (schlankes, rein DSP-basiertes Audio-Modul mit patentfreien Codecs, ohne ML-Runtime) angewiesen sein — jeweils mit vollständigem Graceful Fallback bei fehlendem Modul.
* **Schwergewichte strikt als Sidecar:** ML-, KI-, ONNX- oder große Medien-Pakete (z. B. `fastembed`, `numpy`, `onnxruntime`/`ort`, `ollama`, `whisper.cpp`, WhisperX/FFmpeg) gehören niemals in den Nuitka-Kern. Sie werden ausschließlich über leichtgewichtige Brücken-Plugins per HTTP, `subprocess` oder nachladbare Sidecars angebunden.
* **Eine Codebasis für zwei Welten:** Der geplante Büro- & Post-Modus (`--mode=office` / `BriefmaschinePY`) wird nicht als getrennter Code-Fork gepflegt, sondern über Modi, Plugins und ein eigenes Build-Ziel (`build.ps1 -Target office`) aus derselben Codebasis bedient.

## Artikel 4 — Strikte Pfad- & Nuitka-Disziplin
* **Trennung von Programm und Nutzerdaten:** Globale Einstellungen (`settings.json`), Benutzer-Plugins, eigene Themes, Wörterbücher, CSL-Stile und Profile liegen zwingend im beschreibbaren Benutzerverzeichnis (`get_user_data_dir()` → `%APPDATA%\SchreibmaschinePY\`) — **niemals** im Installationsordner (`C:\Program Files` oder `%LOCALAPPDATA%\Programs\...`).
* **Portable-Modus:** Existiert neben der ausführbaren Datei eine `portable.flag`, werden sämtliche Einstellungen und Nutzerdaten automatisch relativ im Programmordner gespeichert.
* **Nuitka-sichere Asset-Pfade:** Ressourcen unter `assets/` werden über zentrale Pfad-Helfer relativ zum Programmverzeichnis (`sys.executable` im Nuitka-Build) aufgelöst — keine unbedachten `__file__`-Annahmen.
* **Keine Admin-Rechte erforderlich:** Installation, Dateiverknüpfungen (`.dj` / künftig `.djpr`) und Zusatzprogramme (Pandoc, Typst) laufen vollständig im Benutzerkontext (`PrivilegesRequired=lowest`).

## Artikel 5 — Saubere Schichttrennung & Entkopplung
* **Kern kennt keine Plugins:** `core/` und `ui/` dürfen niemals direkt Module aus `plugins/` importieren oder hart verdrahten. Jede Erweiterung läuft ausschließlich über `AppContext`-Hooks in `core/plugins.py` (z. B. `register_element_handler`, `add_panel_button`, `register_export_preprocessor`).
* **Fehlertoleranz:** Ein fehlerhaftes oder deaktiviertes Plugin darf die Hauptanwendung niemals zum Absturz bringen; Kernfunktionen müssen auch ohne aktive Plugins sauber degradieren.
* **UI-Stabilität:** Beim Laden von Projekt- oder Globalwerten in Dialoge/Panels müssen Signal-Schleifen über ein `_loading`-Flag verhindert werden. Fehlende oder ungültige Felder in `settings.json` / `projekt.yaml` fallen immer auf sichere Defaults (`.get(...)`) zurück.

## Artikel 6 — Plugin-Hygiene & Text-Integrität
* **Sauberes Live-Reload ohne Fenster-Leichen:** Jedes Plugin mit nicht-modalen Fenstern (`QDialog.show()`) muss sich zwingend über `ctx.on_unload(...)` schließen und eigene Editor-Markierungen (`ctx.clear_highlights()`) entfernen.
* **Deterministische Hook-Reihenfolge:** Export-Preprocessoren und Import-Postprocessoren deklarieren immer eine `priority` (`10` = früh, `50` = normal, `90` = spät), damit sich Plugins nicht gegenseitig Djot-Syntax zerstören.
* **Schutz fremder Djot-Bereiche:** Textanalyse- und Korrektur-Plugins (`mikrotypografie.py`, `fuellwoerter.py`, künftige Lektorats-Plugins) dürfen YAML-Kopf, Codeblöcke, Inline-Code, `{...}`-Attribute und `{% ... %}`-Notizen niemals verändern (längentreue Maskierung vor Regex-Läufen).
* **Keine stillen Eingriffe in den Autorenstil:** Automatische Korrekturen sind opt-in oder als Vorschau/Hinweis (`⚠`) auszuführen; bei künftigen KI-Lektoraten garantiert ein strikter Python-Diff-Filter, dass nur die explizit erlaubten Änderungen durchgelassen werden.

## Artikel 7 — Typst- & Export-Robustheit
* **Defensive `sys.inputs`:** Da Typst `sys.inputs` immer als Strings übergibt, muss jede `.typ`-Vorlage Werte defensiv und mit sicheren Standardwerten parsen (z. B. `int(sys.inputs.at("columns", default: "1"))`), damit leere Felder den PDF-Build niemals abbrechen.
* **Vorlagen-Unabhängigkeit:** Erweiterte Klassen oder Metadaten im Manuskript dürfen Standard-Typst-Vorlagen nicht mit Fehlern wie `unknown variable` zum Abbruch bringen.

## Artikel 8 — Lizenz- & Release-Disziplin
* **MIT-Lizenz & Drittanbieter-Compliance:** Eigener Code steht unter der MIT-Lizenz (`LICENSE.txt`). Werden in eigenen Rust/PyO3-Modulen Drittanbieter-Crates mit permissiven oder File-Level-Copyleft-Lizenzen (z. B. MIT, BSD-3-Clause, Apache-2.0, MPL-2.0) statisch gelinkt, werden deren Lizenztexte und ggf. Quellenverweise vollständig in `THIRD_PARTY_LICENSES.txt` (im Repo sowie in Setup und Portable-Paket) dokumentiert; patentbelastete Codecs (z. B. AAC) werden nicht ins eigene Binary gebündelt.
* **Saubere Drittanbieter-Trennung:** Fremdlizenzierte Hunspell-Wörterbücher (`.dic`/`.aff`), `openthesaurus.txt` und ausgeschlossene CSL-Stile werden nicht ins Git-Repository oder Release-Paket gebündelt, sondern lokal im Benutzerverzeichnis ergänzt.
* **Versionierung:** `snap_config.ini` ist die führende Versionsquelle für `build.ps1`, Inno Setup und Releases.

## Artikel 9 — Spec-Driven Workflow
* **Erst denken, dann bauen:** Neue Features erhalten einen eigenen Ordner `docs/specs/<nnn>-<feature-name>/` mit:
  1. `spec.md` (fachliches *Was & Warum*, User Stories, Akzeptanzkriterien, Edge Cases — ohne Code),
  2. `plan.md` (technisches *Wie*, betroffene Dateien, Hooks, Nuitka-Prüfpunkte, Risiken),
  3. `tasks.md` (sequenzielle, einzeln testbare Etappen-Checkliste).
* **Verknüpfung mit GitHub Issues:** GitHub Issues dienen als leichtgewichtiges Ideen- und Status-Board. Sobald ein Issue umgesetzt wird, verweist es auf seinen `docs/specs/`-Ordner — keine doppelte Detailpflege.
