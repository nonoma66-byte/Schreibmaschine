# Spec 004 — Transfer-Checkliste für das Ökosystem

**Stand:** SchreibmaschinePY v5.0.0.0 (Plugin-API v2.1 inkl. Plugin-Kapseln & `div:<klasse>`-Hooks)  
**Zielprojekte:** `../Screenmaschine`, `../Kochmaschine`, `../TaxoLang` (TaxoLang-Editor)

Diese Checkliste fasst die direkt übernehmbaren Kernmodule aus SchreibmaschinePY zusammen, dokumentiert die exakt vier Anpassungspunkte pro Ziel-App und zeigt das Muster, wie Geschwister-Plugins eigene Djot-Div-Blöcke (`::: einblendung`, `::: rezept`, `::: steckbrief`, `::: warenkunde`) als faltbare Kapseln mit Hover-Vorschau und Klick-Handler in SchreibmaschinePY einhängen.

---

## 1. Übernehmbare Baukasten-Module

Alle untenstehenden Module sind frei von `plugins/`-Importen und ohne Umbau wiederverwendbar.

| Modul | Zweck | Screenmaschine | Kochmaschine | TaxoLang-Editor |
| :--- | :--- | :---: | :---: | :---: |
| `core/settings.py` | Zentrales `APP_NAME`, `%APPDATA%` & `portable.flag`, Konfig-Persistenz | ✔ | ✔ | ✔ |
| `core/themes.py` | JSON-Themes, Override-Vererbung, Nuitka-sicheres `resolve_theme_asset()` | ✔ | ✔ | ✔ |
| `core/plugins.py` | Plugin-API v2.1 (Services, Events, `run_background`, Kapsel-/Hover-/Klick-Hooks) | ✔ | ✔ | ✔ |
| `core/i18n.py` | Mehrsprachigkeit (`assets/i18n/*.json`) | ✔ | ✔ | ✔ |
| `core/regex_store.py` | Nutzerbezogene Regex-Favoriten (nutzt `settings.get_user_data_dir()`) | optional | ✔ | ✔ |
| `core/typst_runner.py` | Typst-Binary-Erkennung & Subprozess-Ausführung | optional | ✔ | ✔ |
| `core/typst_params.py` | Parser für `// @param`-Header in `.typ`-Vorlagen | optional | ✔ | ✔ |
| `ui/typst_params_widget.py` | Eigenständiges `QWidget`-Formular für `@param`-Vorlagen | optional | ✔ | ✔ |
| `ui/splash.py` | Theme-bewusster Splash-Screen beim Programmstart | ✔ | ✔ | ✔ |
| `ui/hover_preview.py` | Leichtgewichtiges Hover-Popup & Element-Erkennung | ✔ | ✔ | ✔ |
| `ui/capsule_manager.py` | Block-Folding mit Badges (`QTextEdit`, optional mit `djot_core`) | ✔ | optional | optional |
| `core/djot_engine.py` + `core/document_analyzer.py` | Native Rust/`jotdown`-AST-Bridge (`djot_core`) inkl. UTF-16-Offsets | ✔ | optional | — |
| `core/import_pipeline.py` + `ui/fach_import_dialog.py` | Einheitliche CLI→JSON→Jinja2→Djot-Import-Pipeline | optional | ✔ | ✔ |
| `plugins/shortcut_drawer.py` | Durchsuchbare Tastenkürzel-Übersicht (`Shift+F1`) | ✔ | ✔ | ✔ |
| `tools/generate_docs.py` | Automatischer Code- & `@param`-Referenz-Generator (`--check`) | ✔ | ✔ | ✔ |
| `build.ps1`, `installer.iss`, `snap_config.ini` | Nuitka-Standalone + Inno Setup (Benutzer-Installer) + Portable-ZIP | ✔ | ✔ | ✔ |

---

## 2. Die 4 Anpassungspunkte im Ziel-Repository

Nach dem Kopieren der gewünschten Baukasten-Dateien genügen vier gezielte Anpassungen für eine sauber getrennte App-Identität:

1. **App-Name in `core/settings.py`:**
   * Konstante `APP_NAME = "ScreenmaschinePY"` (bzw. `"KochmaschinePY"`, `"TaxoLangEditor"`) setzen.
   * Dadurch trennen sich `%APPDATA%\<APP_NAME>\` (Settings, Themes, Plugins, `regex_store.json`) automatisch sauber von SchreibmaschinePY — im Portable-Modus (`portable.flag`) bleibt weiterhin der Programmordner maßgeblich.
2. **Version in `snap_config.ini` & `main.py`:**
   * `snap_config.ini` (`version=...`) und `APP_VERSION` in `main.py` angleichen; `build.ps1` liest die Version automatisch daraus.
3. **Installer-Metadaten in `installer.iss`:**
   * `AppName`, `AppId` (neue eigene GUID erzeugen!), `OutputBaseFilename` und Dateiverknüpfungen (z. B. `.cook`, `.taxo`, `.dj`) anpassen.
4. **Branding & Assets:**
   * `assets/app.ico`, `assets/splash/` und ggf. Standard-Theme in `assets/themes/` austauschen.

---

## 3. Build-, Packaging- & `.gitignore`-Checkliste

* **Nuitka-Flags (falls zutreffend):**
  * Mit `djot_core`: `--include-package=djot_core`
  * Mit Jinja2-Import-Pipeline: `--include-package=jinja2`
  * Mit SVG-Vorschau im Hover-Popup: `--include-module=PySide6.QtSvg`
* **Externe Rust-CLIs in `assets/bin/` (z. B. `taxolang.exe`, `cook2json.exe`):**
  * **Niemals** kompilierte Binaries ins Git-Repo committen (`.gitignore`: `assets/bin/*.exe` sowie `assets/bin/taxolang`, `assets/bin/cook2json`).
  * Im `build.ps1` **nach** dem Nuitka-Lauf explizit nach `build_nuitka\main.dist\assets\bin\` kopieren, da Nuitka `.exe`-Dateien beim `--include-data-dir` filtert.
* **Keine lokalen Benutzerdaten im Paket:**
  * Im `build.ps1` vor dem Zippen/Inno-Setup private Dateien (`settings.json`, lokale Profil-JSONs) aus `build_nuitka\main.dist\assets\` entfernen.

---

## 4. Plugin-API v2.1: Eigene Djot-Divs als Kapsel + Hover + Klick-Handler

Seit SchreibmaschinePY v5.0.0.0+ können Plugins beliebige Djot-Div-Klassen (`::: einblendung`, `::: rezept`, `::: steckbrief`, `::: warenkunde`) ohne Änderung am Editor-Kern als **faltbare Kapsel**, mit **Hover-Vorschau** und **Strg+Klick-Dialog** ausstatten.

* `ctx.register_capsule_provider(div_class, *, label_fn=None, icon="◆")` faltet mehrzeilige `::: <div_class>`-Blöcke automatisch ein und stellt sie im Editor als farbigen Kapsel-Chip dar.
* `ctx.register_hover_provider("div:<div_class>", cb)` liefert HTML für das Hover-Popup (funktioniert sowohl auf der gefalteten Kapsel als auch im ausgeklappten Block; für einen generischen Fallback über alle Divs steht zusätzlich der Schlüssel `"div"` bereit).
* `ctx.register_element_handler("div:<div_class>", cb)` behandelt `Strg+Klick` (sowie Klick auf die Kapsel-Aktion) und erhält das `info`-Dict (`type`, `start`, `end`, `text`, `content`, `attrs`, `span`, `capsule`, `key`).

```python
PLUGIN_META = {
    "name": "Screenmaschine-Einblendungen",
    "version": "1.0.0",
    "description": "Kapsel, Hover-Vorschau und Dialog für ::: einblendung",
    "category": "Werkzeuge",
}


def register(ctx):
    def _label(raw_text: str, span):
        # Erste nicht-leere Inhaltszeile als Titel der Kapsel nutzen
        lines = [ln.strip() for ln in raw_text.splitlines()[1:-1] if ln.strip()]
        titel = lines[0][:48] if lines else "Unbenannte Einblendung"
        return (f"🎬 Einblendung: {titel}", f"{len(lines)} Zeilen")

    def _hover(info: dict) -> str | None:
        raw = info.get("text", "")
        zeilen = [ln.strip() for ln in raw.splitlines()[1:-1] if ln.strip()]
        vorschau = "<br>".join(zeilen[:4]) or "<i>Leere Einblendung</i>"
        return f"<b>🎬 Einblendung</b><br>{vorschau}"

    def _open_editor(info: dict) -> bool:
        ctx.show_status(f"Einblendung öffnen (Position {info.get('start', 0)})", 3000)
        return True

    ctx.register_capsule_provider("einblendung", icon="🎬", label_fn=_label)
    ctx.register_hover_provider("div:einblendung", _hover)
    ctx.register_element_handler("div:einblendung", _open_editor)
```

> **Hinweis zur Cursor-Anzeige:** `ui/editor.py` zeigt beim Halten von `Strg` über einem Div nur dann den Zeigefinger-Cursor an, wenn für `div:<klasse>` (oder `"div"`) tatsächlich ein `element_handler` oder `hover_provider` registriert ist. Reine Layout-Divs wie `::: zentriert` oder `::: rechts` bleiben davon unberührt.
