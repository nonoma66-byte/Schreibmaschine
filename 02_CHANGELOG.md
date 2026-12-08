# Changelog

## v4.5.0.0 (2026-12-08)
- **D1 — `.djpr`-Projektmanifest & `.zip`-Projekttransport:** Projekte lassen sich direkt per `.djpr`-Datei (inkl. Doppelklick/CLI & Installer-Verknüpfung) öffnen und portabel als `.zip` exportieren/importieren (ohne `.snapshots/` und Cache, mit Zip-Slip- und Konfliktschutz).
- **D2 & B5 — Zweistufige Export- & Theme-Vorgaben:** Globale Export-Standardwerte in `settings.json` (neuer Tab *Export-Standardwerte*), projektspezifische Überschreibungen und Projekt-Theme in `projekt.yaml` inkl. automatischem Theme-Wechsel beim Öffnen/Schließen von Projekten.
- **D3a — Typst-`@param`-Rückkanal:** Entkoppelter Parser `core/typst_params.py` (`str`, `int`, `float`, `bool`, `choice`, `meta`, `group`, `hint`), dynamischer Abschnitt *Vorlagen-Optionen* im Export-Dialog (Buch- & Brief-Vorlagen) und annotierte Referenzvorlage `assets/templates/buch_artikel_a4.typ`.
- **D3b — Gemeinsamer Regex-Verlauf & Favoriten-Speicher:** Persistentes `core/regex_store.py` (`regex_patterns.json`, Portable-sicher, Verlauf max. 20 + benannte Favoriten mit `$1`-Gruppen), Plugin-Zugriff über `ctx.regex_store` und neue Favoriten-/Verlaufs-Leiste im Suchdialog.
- **Kern & Robustheit:** Nuitka-sichere Pfade (`i18n`, Wörterbücher, rotierendes `error.log`), gemeinsamer `core/typst_runner.py`, Services & Event-Emit in der Plugin-API v2.1 sowie automatisierte Testsuite (`tests/`).

## v4.3.0.1 (2026-12-01 17:12)
- Minipatch

## v4.3.0.0 (2026-11-29 19:43)
- Version Upgrade/README überarbeitet

## v4.2.4.3 (2026-11-29 18:15)
- Plugin API 2.1 implementiert

## v4.2.4.2 (2026-11-29 16:59)
- Readme auf aktuelle Version gesetzt

## v4.2.4.1 (2026-11-29 16:44)
- Initiales Git

## v4.2.4 (2026-11-26 16:11)
- Plugins neu: daisy_Wheel-Plugin und Chassis-Picker-Plugin, Splash-Screen angepasst

## v4.1.3 (2026-11-26 13:57)
- Themes fertig implementiert, Settigs-Bug für Export behoben

## v4.1.1 (2026-11-26 12:08)
- Anpassungen für Nuitka (Icon-Implemetation)

## v4.1.0 (2026-11-25 14:56)
- Plugins erstellt, UI für Themes vorbereitet, Splashscreen mit Statusleiste eingefügt

## v4.0.0 (2026-11-25 11:18)
- Plugin API integriert

