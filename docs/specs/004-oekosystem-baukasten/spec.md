# Spec 004: Ökosystem-Baukasten & Transfer-Vorbereitung (Kochmaschine & TaxoLang-Editor)

**Status:** Abgeschlossen (AP 1 in Spec 005 Etappe 3.2, AP 2 & AP 3 direkt im Anschluss — transferbereit für Kochmaschine & TaxoLang-Editor)  
**Bezug:** GitHub Issue #2 (*Optische Beruhigung*), Geschwisterprojekte `../Kochmaschine` & `../TaxoLang`

---

## 1. Ziel

SchreibmaschinePY liefert bereits ~85–90 % des technischen Fundaments für die beiden Geschwisterprojekte **Kochmaschine** (Cooklang-Desktop-Werkstatt + Typst-Etiketten/Druck) und den **TaxoLang-Editor** (`.taxo`-Editor + Steckbrief-Druck).

Vor dem eigentlichen Transfer der Kernmodule schließen wir **drei gezielte, kleine Lücken** direkt in SchreibmaschinePY, sodass alle drei Anwendungen dieselben getesteten Bausteine schmerzfrei übernehmen können — ohne dreifache Nacharbeit.

---

## 2. Bereits transferbereite Bausteine (Stand v4.5.2.0)

| Bereich | Module | Nutzen in Kochmaschine / TaxoLang |
| :--- | :--- | :--- |
| **Plugin-API v2.1** | `core/plugins.py` | Services (`warenkunde`), Events (`emit`/`on`), `run_background()`, `render_typst()`, Konfig-Speicher |
| **Typst-Satz & `@param`** | `core/typst_runner.py`, `core/typst_params.py` | Rezept-/Etikettendruck (Spalten, Zeilen, Startposition) & TaxoLang-Steckbriefe |
| **Themes & Assets** | `core/themes.py`, `ui/splash.py` | JSON-Themes, Nuitka-sicherer `resolve_theme_asset()`, Override-Vererbung, Theme-Splashscreens |
| **Basis-Infrastruktur** | `core/settings.py`, `core/i18n.py`, `core/regex_store.py` | Portable-Modus (`portable.flag`), Übersetzungen, Regex-Favoriten |
| **UI & Plugins** | `plugins/shortcut_drawer.py`, `ui/highlighter.py` (Vorlage) | Durchsuchbare Tastenkürzel-Übersicht (`Shift+F1`), Syntax-Highlighting-Architektur |
| **Tooling & Build** | `tools/generate_docs.py`, `build.ps1`, `installer.iss` | AST-/Typst-Doku-Generator, Nuitka-Standalone + Inno Setup + Portable-ZIP |

---

## 3. Offene Arbeitspakete vor dem Transfer

### AP 1 — `hover_providers` & `element_handlers` im Editor scharfschalten (Issue #2 / F1 & F2)
* **Ausgangslage:** `AppContext.register_hover_provider(element_type, cb)` und `AppContext.register_element_handler(element_type, cb)` sind in `core/plugins.py` bereits als API v2.1 definiert, werden von `ui/editor.py` aber noch nicht aktiv aufgerufen.
* **Anforderungen:**
  1. `ui/editor.py` erkennt Elementtypen unter dem Mauszeiger (Hover mit kurzem Debounce) sowie bei `Strg+Klick` (inkl. Cursor-Wechsel auf `PointingHandCursor`) bzw. über einen optionalen dezenten Kontext-Chip am Zeilenrand.
  2. Aufruf aller über `PluginManager.hover_providers` bzw. `element_handlers` registrierten Callbacks (generisch erweiterbar für beliebige `element_type`-Kennungen wie `"image"`, `"table"`, `"footnote"`, `"citation"`, später auch `"ingredient"`, `"recipe"`, `"taxon"`).
  3. **Standard-Provider in SchreibmaschinePY:**
     * **Bild:** Hover-Tooltip mit kleinem Thumbnail & Pfad; `Strg+Klick` öffnet `plugins/bilder.py` (Bearbeitungsmodus).
     * **Tabelle:** `Strg+Klick` öffnet `TableEditorDialog` direkt für den Tabellenblock.
     * **Fußnote (`[^id]`):** Hover-Tooltip zeigt den Fußnotentext.
     * **Zitat (`[@key]`):** Hover-Tooltip zeigt Kurzinfo aus `literatur.bib`; `Strg+Klick` öffnet `plugins/bib_editor.py` direkt auf dem Eintrag.
  4. **Ökosystem-Vorteil:** Kochmaschine kann sofort Hover-Tooltips für `@Zutat` (über den `warenkunde`-Service aus TaxoLang) und Klick-Handler für `::: rezept` einhängen; der TaxoLang-Editor nutzt denselben Mechanismus für `&Harmoniert`, `@Taxon` und Bilddateien.

### AP 2 — Wiederverwendbares `TypstParamsWidget` (`ui/typst_params_widget.py`)
* **Ausgangslage:** `core/typst_params.py` ist sauber entkoppelt, die Qt-Formularerzeugung für `@param`-Felder (`str`, `int`, `float`, `bool`, `choice`, `group`, `hint`) lebt aber noch direkt in `ui/export_dialog.py`.
* **Anforderungen:**
  1. Auslagerung in ein eigenständiges, leichtgewichtiges `QWidget` (`ui/typst_params_widget.py`) ohne Abhängigkeit von Buch-/Projekt-Logik.
  2. Klare API: `load_template(path_or_source, initial_values=...)`, `get_values() -> dict[str, str]`, `reset_defaults()`, Signal `valuesChanged`.
  3. `ui/export_dialog.py` nutzt dieses Widget ohne sichtbare Verhaltensänderung.
  4. **Ökosystem-Vorteil:** Direkt übernehmbar für den Kochmaschinen-Etiketten-/Rezept-Druckdialog (Raster, Ränder, Startposition) und TaxoLang-Steckbriefe.

### AP 3 — App-Identität zentral parametrisieren (`APP_NAME`)
* **Ausgangslage:** Der Ordnername `"SchreibmaschinePY"` für `%APPDATA%\SchreibmaschinePY` (Settings, Themes, Plugins, Logs) ist aktuell an mehreren Stellen direkt ausgeschrieben.
* **Anforderungen:**
  1. Zentrale Konstante (z. B. `APP_NAME = "SchreibmaschinePY"` in `core/settings.py`), die von `core/settings.py`, `core/themes.py`, `core/plugins.py` und `main.py` einheitlich verwendet wird.
  2. 100 % rückwärtskompatibel für bestehende SchreibmaschinePY-Installationen & Portable-Modus.
  3. **Ökosystem-Vorteil:** Beim Transfer in `Kochmaschine` oder `TaxoLang` genügt eine einzige Konstanten-Änderung für saubere, getrennte Konfigurationsverzeichnisse.

---

## 4. Danach / Weiterführende Issues (Parkplatz)

* **Issue #1 (`core/downloader.py`):** Zentraler Ressourcen-Downloader (Wörterbücher, OpenThesaurus, CSL — später auch nützlich für TaxoLang-Profile / Typst-Vorlagen).
* **Issue #7 (Stufe 2):** Optionales lokales Ollama-Lektorat *(Stufe 1 ist mit `plugins/komma_lektorat.py` bereits erledigt)*.
* **Issue #5 (`word_zu_typst.py`), #6 (Offline-Diktat / Whisper), #4 (Büro- & Postmodus / `BriefmaschinePY`).**

---

## 5. Empfohlene Reihenfolge für die nächste Sitzung

1. **AP 3 (`APP_NAME`)** — klein & schnell (ca. 15 Min., sofort testbar).
2. **AP 2 (`ui/typst_params_widget.py`)** — sauberer Refactor mit Unit-Tests.
3. **AP 1 (Hover-Tooltips & `Strg+Klick`-Handler in `ui/editor.py`)** — schließt gleichzeitig die Kernpunkte von Issue #2 und macht Plugin-API v2.1 im Editor komplett lebendig.
4. Optional danach: **Transfer-Checkliste** abarbeiten und `Kochmaschine` oder `TaxoLang-Editor` auf Basis dieses Baukastens anlegen.
