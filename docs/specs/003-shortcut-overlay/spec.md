# Spec 003: Shortcut-Spickzettel (Overlay-Plugin)

* **Status:** Freigegeben
* **Ziel-Komponente:** `plugins/shortcut_drawer.py` (Kategorie: *Optik & UI*, Plugin-API v2.1)

---

## 1. Ziel & Motivation (Warum?)

Mit wachsendem Funktionsumfang und zahlreichen Plugins sind Tastenkürzel (wie `Strg+Umschalt+T`, `Strg+Alt+B`, `F6`–`F12`, `Strg+Umschalt+E/X/M/N`) im Schreiballtag leicht zu vergessen. Ein leichtgewichtiges **Shortcut-Overlay** blendet jederzeit auf einen Tastendruck (`Umschalt+F1`) alle verfügbaren Kern- und Plugin-Tastenkürzel übersichtlich gruppiert als Tastenkappen-Spickzettel ein — inklusive Live-Suche, direkter Ausführung per Klick und optionalem Pin-Modus zum Offenlassen während des Schreibens.

---

## 2. Funktionale Anforderungen

1. **Aufruf & Ein-/Ausblenden:**
   * Tastenkürzel **`Umschalt+F1`** (bewusst direkt neben `F1` Djot-Syntaxhilfe), Eintrag im `Plugins → Optik & UI`-Menü, in der Befehlspalette (`Strg+P`) sowie ein dezenter Statusleisten-Button (`⌨ ?`).
   * **Standard-Modus (Overlay-Popup):** Zentriert über dem Hauptfenster/Editor; schließt sofort per `Esc`, Klick außerhalb des Overlays oder erneutem `Umschalt+F1`.
   * **Pin-Modus (`📌`):** Ein Umschalter oben im Overlay dockt den Spickzettel **links, halbtransparent über dem linken Panel/Schreibtischrand exakt bis zum linken Blattrand** an (1-spaltig, verfolgt Fenstergröße & Splitter-Verschiebung automatisch). Der Unpin-Button (`📌 Lösen`) und `✕` bleiben dabei stets kompakt sichtbar und klickbar.
2. **Dynamische Live-Sammlung (kein veralteter statischer Text):**
   * Liest alle Kernbefehle (`window.get_core_commands()`), alle aktiven Plugin-Befehle (`plugin_manager.commands`) sowie die direkten Editor-Formatierungs-/Zoom-/Überschriften-Shortcuts (`Strg+B`, `Strg+I`, `Strg+1`–`6`, `Strg+P`, `Strg++`/`-`/`0` usw.) live beim Öffnen.
   * Automatische Gruppierung in übersichtliche Rubriken (*Datei & Projekt*, *Formatierung & Djot*, *Lektorat & Suche*, *Ansicht & Mechanik*, *Plugins*).
   * Optionaler Schalter *„Auch Befehle ohne Kürzel“* (Standard: aus, Fokus auf echte Shortcuts).
3. **Live-Filter & direkte Ausführung:**
   * Beim Öffnen ist das Suchfeld direkt fokussiert (filtert nach Befehlsname, Tastenkürzel, Kategorie und Keywords).
   * Ein Klick auf einen Eintrag (oder `Enter` auf den ersten Treffer) führt den zugehörigen Befehl direkt aus und schließt das Overlay (im nicht-angepinnten Modus).
4. **Theme-Anpassung & Plugin-Hygiene (Verfassung Artikel 5 & 6):**
   * Passt Farben automatisch an das aktive Theme (`ctx.theme`, inkl. Event `on_theme_changed`) an und rendert Tastenkürzel als gut lesbare Tastenkappen (`Strg`, `Umschalt`, `T`).
   * Schließt und entfernt Overlay sowie Statusleisten-Button rückstandsfrei über `ctx.on_unload(...)`.

---

## 3. Akzeptanzkriterien

1. `Umschalt+F1` öffnet das zentrierte Overlay mit Live-Kürzeln aus Kern und aktiven Plugins; `Esc` oder Klick daneben schließt es sofort.
2. Aktivieren des Pin-Schalters hält das Fenster beim Weiterarbeiten im Editor offen.
3. Klick auf einen Shortcut-Eintrag löst den dahinterliegenden Befehl zuverlässig aus.
4. Bei Plugin-Neuladen (`on_unload`) bleiben keine Fenster-Leichen oder doppelten Statusleisten-Buttons zurück.
