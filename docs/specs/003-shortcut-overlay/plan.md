# Plan 003: Shortcut-Spickzettel (`plugins/shortcut_drawer.py`)

## Betroffene Dateien

* **Neu:** `plugins/shortcut_drawer.py` (eigenständiges Plugin nach API v2.1, null Kern-Änderungen erforderlich!)
* **Neu (lokale Tests):** `tests/test_shortcut_drawer.py`
* **Doku-Update:** `docs/referenz/plugins.md`, `README.md`, `README.en.md` via `tools/generate_docs.py --sync-readme`

## Technische Architektur

1. **Daten- & Normalisierungslogik (ohne Qt-Dialog-Abhängigkeit testbar):**
   * `ShortcutEntry` Dataclass (`title`, `shortcut`, `tokens`, `category`, `source`, `keywords`, `callback`).
   * `normalize_shortcut_tokens(raw: str) -> list[str]`: vereinheitlicht englische (`Ctrl`, `Shift`, `Return`, `Escape`) und deutsche (`Strg`, `Umschalt`) Schreibweisen zu sauberen Tastenkappen-Tokens (`["Strg", "Umschalt", "T"]`).
   * `collect_shortcut_entries(ctx, include_without_shortcut: bool = False) -> list[ShortcutEntry]`:
     - Übernimmt Kernbefehle inkl. Callback aus `ctx.window.get_core_commands()`.
     - Ergänzt direkte Editor-Shortcuts (`Strg+P`, `Strg+B`, `Strg+I`, `Strg+Alt+H/T`, `Strg+Umschalt+F/M/N`, `Strg+1..6`, `Strg++/-/0`) ohne Dubletten.
     - Übernimmt alle aktiven Plugin-Befehle inkl. Callback aus `ctx.window.plugin_manager.commands` (mit Fallback auf `ctx.get_all_commands()`).
   * `categorize_entry(...)` ordnet jeden Eintrag in eine von 5 klaren Gruppen (*Datei & Projekt*, *Text & Djot*, *Lektorat & Suche*, *Ansicht & Mechanik*, *Plugins*).
   * `filter_shortcut_entries(entries, query)` filtert case-insensitiv über Titel, Shortcut, Kategorie und Keywords.

2. **Overlay-UI (`ShortcutOverlayDialog(QDialog)`):**
   * Zwei Fenster-Modi über umschaltbaren Pin-Button:
     - **Ungepinnt (Standard):** `Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint` — schließt automatisch bei Klick außerhalb oder `Esc`, zentriert über `ctx.window`.
     - **Angepinnt (`📌`):** `Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint` (mit normaler, verschiebbarer Fenster-Titelleiste), bleibt beim Tippen im Editor offen.
   * Zwei-Spalten-Kartenlayout (`QScrollArea` mit responsivem 2-Spalten-Grid pro Kategorie), kompakte Tastenkappen-Badges, Live-Suchfeld mit `Enter` → ersten Treffer ausführen.
   * Theme-Styling direkt aus `ctx.theme` (`paper_bg`, `text_color`, `accent_color`, `ui_bg`, `ui_border`) mit sauberer Kontrast-Ableitung für helle & dunkle Themes.

3. **Plugin-Hygiene & Persistenz:**
   * Merkt sich `include_without_shortcut` in `ctx.load_config()` / `ctx.save_config()`.
   * `ctx.add_status_widget(btn)` + `ctx.on("on_theme_changed", ...)` + `ctx.on_unload(_cleanup)` schließt das Fenster und entfernt das Status-Widget rückstandsfrei.

## Nuitka- & Verfassungs-Prüfung

* Nur Python-Stdlib + `PySide6` (Artikel 3).
* Keine Imports aus `plugins/` in `core/` oder `ui/` (Artikel 5).
* `ctx.on_unload` verhindert Fenster-Leichen beim Live-Reload (Artikel 6).
