# Spec 013: Umschaltbare Papier-Lesevorschau (`plugins/papier_vorschau.py`)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.2.0
* **GitHub-Issue:** `#2` (*optische Beruhigung — Teil F3: Umschaltbare Papieransicht*)
* **Basis-Stand:** v5.1.0.0 (`djot_core` / `jotdown`, `register_view_mode`, `switch_view_mode`, Theme-System mit `button_bg`/`input_bg`)
* **Verfassungs-Bezug:** Artikel 1 (kein Eingriff in die `.dj`-Datei), Artikel 2 (100 % offline, ohne Pandoc/Typst-Zwang für die Lesevorschau), Artikel 3 (nutzt bestehendes Rust-Modul `djot_core`/`jotdown` mit sicherem Python-Fallback + PySide6 `QTextBrowser` — kein schweres QtWebEngine!), Artikel 5 (reines Plugin über `register_view_mode`, Kern kennt Plugin nicht), Artikel 6 (`on_unload` räumt View-Mode sauber ab), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Beim Korrekturlesen langer Kapitel stören selbst minimierte Djot-Marker (`*`, `_`, `:::`, `[^1]`, `[@key]`) gelegentlich den Lesefluss — gleichzeitig möchte man nicht für jeden schnellen Lese-Check erst ein PDF über Pandoc & Typst kompilieren.

Das Plugin **`plugins/papier_vorschau.py`** ergänzt SchreibmaschinePY um eine blitzschnelle, **umschaltbare Papier-Lesevorschau** (`F5` / Button im Ansicht-Panel): Ein Klick verwandelt den mittleren Editor-Bereich (`center_stack` via `ctx.register_view_mode`) in ein ruhig gesetztes **Buch- oder Dokument-Blatt im aktuellen Theme** — gerendert in wenigen Millisekunden durch das bereits vorhandene native Rust-Modul `djot_core` (`jotdown`) mit automatischem Python-Fallback.

---

## 2. User Stories

* **US-1 (Sofortiges Umschalten beim Korrekturlesen):** Als Autor möchte ich mit einem Tastendruck (`F5`) oder Klick im Ansicht-Panel zwischen dem Djot-Editor und einer ruhigen, sauber gesetzten Lesevorschau hin- und herschalten können, ohne eine externe App öffnen zu müssen.
* **US-2 (Echtes Lesegefühl im aktuellen Theme):** Als Autor möchte ich, dass die Lesevorschau mein aktives Theme (z. B. warmes Steampunk-Pergament, Historiker-Bütten oder dunkles Nacht-Theme) automatisch übernimmt und mir angenehme Buchtypografie (Serifenschrift, Zoom, Blocksatz-Umschalter) bietet.
* **US-3 (Reinfassung vs. Lektorats-Ansicht):** Als Autor möchte ich in der Lesevorschau umschalten können, ob Lektorats-Markierungen (`{+Einfügung+}`, `{-Streichung-}`, `{% Notiz %}`) farbig sichtbar sind oder ob ich die **fertige Reinfassung** (Einfügungen übernommen, Streichungen & Notizen ausgeblendet) zum flüssigen Korrekturlesen sehe.
* **US-4 (Vollständige Djot- & Projekt-Treue):** Als Autor möchte ich, dass YAML-Kopf (Titel/Autor), Überschriften, Tabellen, Ausrichtungen (`::: zentriert`/`rechts`), Feinsatz-Spans (`.sperren`, `.kapitaelchen`, `.versalien`, `.unterstrichen`), lokale Bilder, klickbare Fußnoten und BibTeX-Zitate (`[@key]`) sinnvoll und lesbar dargestellt werden.
* **US-5 (Direkt beim Kapitelwechsel & Zurückspringen):** Wenn ich im linken Projektbaum ein anderes Kapitel anklicke, soll sich die Lesevorschau automatisch aktualisieren — und per Doppelklick oder `Esc`/`F5` bin ich sofort wieder im Editor.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Schnelles Djot-zu-HTML-Rendering (`djot_core` + Python-Fallback)
* **Natives Rust-Rendering (`djot_core.render_html`):** `djot_core` (`jotdown`) wird um eine schlanke, rein additive Funktion `render_html(text: str) -> str` ergänzt, die Djot (nach optionalem YAML-Frontmatter) in wenigen Millisekunden zu sauberem HTML wandelt.
* **100 % sicherer Python-Fallback (`core/djot_engine.py`):** Fehlt `djot_core` oder eine ältere kompilierte Version kennt `render_html` noch nicht, übernimmt ein kompakter Python-Fallback in `core/djot_engine.py`, sodass die Lesevorschau niemals abstürzt.
* **SchreibmaschinePY-Sonderfunktionen in der Vorschau:**
  * **YAML-Frontmatter:** Wird sauber vom Fließtext getrennt und auf Wunsch als dezenter Kopfbereich (*Titel*, *Untertitel*, *Autor*) oben auf dem Blatt dargestellt.
  * **Lektorats-Modus (Umschalter in der Kopfleiste):**
    * *Lektorat sichtbar:* `{+neu+}` (grün unterlegt), `{-alt-}` (rot durchgestrichen), `{% Notiz %}` (dezente Rand-/Kasten-Notiz), `{=Marker=}` (Textmarker-Farbe).
    * *Reinfassung (Lese-Simulation):* `{+neu+}` als normaler Text, `{-alt-}` und `{% Notiz %}` ausgeblendet — ideal zum lauten Vorlesen und Prüfen des Sprachflusses!
  * **Ausrichtungen & Feinsatz:** `::: zentriert` / `::: rechts` / `::: hinweis`, sowie `.kapitaelchen`, `.versalien`, `.unterstrichen`, `.sperren` werden als passendes HTML/CSS für `QTextBrowser` aufbereitet.
  * **Lokale Bilder:** Relative Bildpfade (z. B. `bilder/foto.jpg`) werden automatisch gegen den aktuellen Dokument- bzw. Projektordner (`baseUrl`) aufgelöst und in passender Breite im Blatt angezeigt.
  * **Fußnoten & BibTeX-Zitate:** Fußnoten (`[^1]`) sind im `QTextBrowser` anklickbar (Sprung zur Fußnote am Seitenende und zurück); BibTeX-Zitate (`[@key]`) zeigen auf Wunsch den Kurzbeleg (Autor, Jahr) aus `literatur.bib` statt des rohen `@key`.
  * **Raw-Typst-Blöcke (z. B. komplexe Tabellen):** Werden nicht als kaputter Code angezeigt, sondern über die bereits vorhandene Offline-Brücke (`core/tables.py` für Tabellen bzw. dezenter Hinweis-Kasten für sonstige `=typst`-Blöcke) lesbar aufbereitet.

### 3.2 Plugin-UI & Bedienung (`plugins/papier_vorschau.py`)
* **Registrierung (Plugin-API v2.1):**
  * Kategorie: *Optik & UI*, `register_view_mode("papier_vorschau", "Papier-Vorschau", widget, shortcut="F5", on_activate=...)`.
  * Zusätzlicher Toggle-Befehl in *Plugins → Optik & UI* und `Strg+P` (*„Papier-Vorschau umschalten (F5)“*) sowie Schnell-Button im **Ansicht**-Panel (`ctx.add_panel_button("view", ...)`).
  * `F5` schaltet intelligent hin und her (Editor → Papier-Vorschau → Editor); `Esc` in der Vorschau kehrt ebenfalls direkt zum Editor zurück.
* **Schlanke Kopfleiste über dem Lese-Blatt:**
  * Button **„← Zurück zum Editor (F5)“**,
  * Schriftstil-Wahl: **Buch-Serif** (*Georgia / Libertinus Serif*) vs. **Schreibmaschine** (aktuelle Editor-Schrift),
  * **Blocksatz**-Schalter,
  * **Lektorat**-Auswahl (*Reinfassung* vs. *Änderungen sichtbar*),
  * **Zoom** (`A−` / `100 %` / `A+`, persistent gespeichert),
  * Dezente Wort-/Lesezeit-Anzeige (z. B. *„1.110 Wörter · ~5 Min. Lesezeit“*).
* **Theme-Anpassung & Lese-Blatt:**
  * Zentriertes Blatt (max. komfortable Lesebreite, z. B. ~680–760 px) auf dem Theme-Schreibtisch (`desk_bg`), mit `paper_bg`, `paper_border`, `text_fg`, `heading_fg`, `footnote_fg`, `highlight_bg`, `code_bg`, `insert_fg`, `delete_fg`.
  * Reagiert live auf `on_theme_changed`, `on_document_opened` und `on_text_changed_debounced` (aktualisiert sich automatisch, wenn im Projektbaum ein anderes Kapitel gewählt wird, und behält nach Möglichkeit die relative Scroll-Position bei!).
* **Schnell-Rücksprung in den Editor:**
  * Ein Klick auf *„Hier im Editor weiterarbeiten“* (oder Doppelklick auf einen Absatz / `Esc`) wechselt zurück in den Editor und setzt den Cursor nach Möglichkeit auf den entsprechenden Abschnitt (z. B. anhand der relativen Position oder Überschrift).

---

## 4. Akzeptanzkriterien

1. **Blitzschnelles Rendering:** Ein 10.000-Wörter-Kapitel rendert in unter 150 ms in der Vorschau (via `djot_core.render_html`, ohne Pandoc/Typst-Aufruf).
2. **Sauberer Fallback:** Auch ohne `djot_core.render_html` (simuliert im Test) liefert `core/djot_engine.render_html()` gültiges, lesbares HTML ohne Absturz.
3. **Nahtloser Toggle & Kapitelwechsel:** `F5` wechselt zwischen Editor und Papier-Vorschau hin und her; beim Öffnen eines anderen Kapitels aktualisiert sich die sichtbare Lesevorschau automatisch.
4. **Lektorat-Umschalter korrekt:** Im Modus *Reinfassung* erscheinen `{+Text+}` als normaler Fließtext, während `{-alt-}` und `{% Notiz %}` komplett ausgeblendet sind; im Modus *Änderungen sichtbar* werden beide farbig markiert dargestellt.
5. **Bilder, Tabellen, Ausrichtungen & BibTeX:** Lokale Bilder werden korrekt über die `baseUrl` referenziert, `::: zentriert`/`rechts` richtig ausgerichtet, Djot-Tabellen als HTML-Tabellen gerendert und bekannte `[@key]`-Zitate lesbar aufbereitet.
6. **Theme- & Plugin-Hygiene:** Theme-Wechsel aktualisieren das Blatt sofort; beim Deaktivieren/Neuladen von `papier_vorschau.py` schaltet das Fenster automatisch zurück in den Editor und entfernt View-Mode & Panel-Button sauber ohne Absturz (Artikel 6).

---

## 5. Edge Cases & Schutzregeln

* **Externe Links (`http://` / `https://`):** Ein Klick auf einen Web-Link in der Vorschau öffnet ihn sicher im Standardbrowser (`QDesktopServices.openUrl`) statt den `QTextBrowser` auf eine leere Seite zu navigieren; interne `#anker` (Fußnoten/Überschriften) springen sanft im Dokument.
* **Sehr große Bilder:** Bilder im HTML werden auf eine maximale Breite begrenzt, damit sie niemals horizontal aus dem Lese-Blatt überlaufen.
* **Leeres Dokument:** Zeigt einen freundlichen, ruhigen Platzhaltertext statt eines weißen Fehlerkastens.
* **Deaktivierter Editor-Text / Fokus:** Beim Zurückschalten in den Editor erhält `ctx.editor` sofort wieder den Tastaturfokus (`setFocus()`), sodass man unmittelbar weiterschreiben kann.

---

## 6. Nicht-Ziele (Out of Scope)

* **Seitengenauer Druck-Umbruch / PDF-Ersatz:** Die Papier-Lesevorschau ist eine schnelle, fließende Lese- und Korrekturansicht (HTML in `QTextBrowser`); für exakten Buchdruck-Umbruch bleibt der Typst-PDF-Export zuständig.
* **Einbindung von `QtWebEngine`:** Bewusst ausgeschlossen, um den Nuitka-Build schlank (~62 MB statt +180 MB Chromium) zu halten (Artikel 3).
* **Inline-Editieren direkt in der HTML-Vorschau:** Geschrieben wird weiterhin im Djot-Editor; die Vorschau dient dem ruhigen Lesen und Korrektur-Prüfen.
