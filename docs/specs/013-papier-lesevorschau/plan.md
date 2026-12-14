# Plan 013: Umschaltbare Papier-Lesevorschau (`plugins/papier_vorschau.py`)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **GitHub-Issue:** `#2` (Teil F3)
* **Ziel-Release:** v5.2.0
* **Architektur-Leitplanken:** Verfassung Artikel 1, 2, 3, 5, 6, 9 (`constitution.md`)

---

## 1. Architektur-Übersicht

`MainWindow` und `PluginManager` besitzen bereits vollständigen Support für `register_view_mode`, `switch_view_mode`, `toggle_view_mode` und `remove_view_mode` (inkl. automatischem `editor.setFocus()` beim Zurückschalten und sauberem Abräumen beim Plugin-Reload). Daher bleibt der UI-Kern komplett unberührt:

```text
djot_core/src/lib.rs  (+12 Zeilen Rust)
  └── render_html(text: &str) -> String   (jotdown::html::render_to_string, YAML übersprungen)

core/djot_engine.py
  └── render_html(text: str) -> str       (nutzt djot_core.render_html mit sicherem Python-Fallback)

plugins/papier_vorschau.py  (Kategorie: "Optik & UI", API v2.1)
  ├── prepare_djot_for_preview(...)       (YAML-Banner, Lektorat Reinfassung/Sichtbar, BibTeX-Kurzbelege,
  │                                        =typst-Tabellen über core/tables.py, Feinsatz-Klassen)
  ├── build_preview_html(...)             (QTextBrowser-optimiertes HTML/CSS im aktiven Theme)
  ├── PaperPreviewWidget(QWidget)         (Kopfleiste + zentriertes QTextBrowser-Papierblatt,
  │                                        baseUrl für lokale Bilder, externe Links im Browser,
  │                                        Esc/Doppelklick -> Rücksprung in Editor)
  └── register(ctx)                       (register_view_mode("papier_vorschau", ..., shortcut="F5")
                                           + Ansicht-Panel-Button + Events + on_unload)
```

---

## 2. Betroffene Dateien & Änderungen

1. **`djot_core/src/lib.rs`**
   * Neue `#[pyfunction] fn render_html(text: &str) -> String`: überspringt optionales YAML-Frontmatter via bestehendem `detect_frontmatter(text)` und rendert den Djot-Körper mit `jotdown::html::render_to_string(Parser::new(body))`.
   * Registrierung in `#[pymodule] fn djot_core(...)` + Neubau via `uv sync --reinstall-package djot-core`.
2. **`core/djot_engine.py`**
   * Neue Funktion `render_html(text: str) -> str`: ruft bevorzugt `djot_core.render_html(text)` auf und fällt bei fehlender Erweiterung/Funktion automatisch auf `_fallback_render_html(text)` (sauberes, sicheres Stdlib-HTML-Rendering für Überschriften, Absätze, Listen, Zitate, Tabellen, Bilder, Inline-Formatierung) zurück.
3. **`plugins/papier_vorschau.py`** *(neu)*
   * `PLUGIN_META`: `name="Papier-Lesevorschau"`, `version="1.0"`, `category="Optik & UI"`.
   * `extract_yaml_banner(text)` -> trennt YAML-Frontmatter sauber ab und liest `title`/`titel`, `subtitle`/`untertitel`, `author`/`autor`.
   * `prepare_djot_for_preview(...)`:
     * Lektorats-Modus `clean` (*Reinfassung*): entfernt `{% … %}` und `{-…-}`, entpackt `{+…+}` zu normalem Text.
     * Lektorats-Modus `tracked` (*Änderungen sichtbar*): wandelt `{+…+}`, `{-…-}`, `{% … %}` in semantische HTML-Spans (über `=html`-Inlines bzw. Post-Pass), damit `QTextBrowser` sie im Theme-Stil farbig darstellt.
     * BibTeX-Kurzbelege: liest bei vorhandener `ctx.bib_path` gecacht `(Autor, Jahr)` aus `literatur.bib` und ersetzt `[@key]` lesbar in der Vorschau (ohne das Manuskript anzutasten!).
     * Komplexe `=typst`-Tabellenblöcke: rendert Tabellen über `core.tables.parse_typst_table_block` direkt als sauberes HTML-`<table>`.
   * `postprocess_preview_html(...)`: übersetzt Djot-Klassen (`class="zentriert"`, `class="rechts"`, `class="hinweis"`, `class="kapitaelchen"`, `class="versalien"`, `class="unterstrichen"`, `class="sperren"`) in `QTextBrowser`-kompatible Inline-/CSS-Formatierungen und begrenzt Bilder auf passende Blattbreite.
   * `PaperPreviewWidget`: Kopfleiste (Zurück `F5`, Schrift *Buch-Serif* / *Schreibmaschine*, Blocksatz, Lektorat *Reinfassung* / *Änderungen*, Zoom `A−`/`100 %`/`A+`, Wortzahl + Lesezeit), zentriertes `QTextBrowser`-Papierblatt, Scroll-Erhalt beim Live-Update, `Esc`/Doppelklick-Rücksprung in den Editor.
4. **`tests/test_spec013_papier_vorschau.py`** *(neu)*
   * Unit-, Performance- (10.000 Wörter < 150 ms), Fallback- und Headless-Qt-Tests (`register_view_mode`, `F5`-Toggle, Lektorat-Modi, Theme-Update, `on_unload`).
