# Spec 002: Lektorat — Komma- & Satzanfang-Hinweise (80/20 ohne KI)

* **Status:** Freigegeben (Stufe 1), Stufe 2 (Ollama) im Parkplatz
* **GitHub-Issue:** #7 (`Lektorat: Komma-Hinweise (80/20 ohne KI) & späterer Ollama-Komma-/Großschreib-Filter`)
* **Ziel-Komponente:** `plugins/komma_lektorat.py` (Kategorie: *Lektorat*)

---

## 1. Ziel & Motivation (Warum?)

Beim Schreiben längerer Texte schleichen sich schnell fehlende Kommas vor eindeutigen Nebensätzen/Infinitivgruppen oder versehentlich kleingeschriebene Satzanfänge ein. Statt eines schweren externen Servers (LanguageTool/Java) oder einer großen KI-Installation bietet Stufe 1 sofort nutzbare, 100 % offline laufende **80/20-Hinweise (`⚠`)** mit Vorschau und Einzel-Übernahme — ohne still in den Autorenstil einzugreifen.

---

## 2. Funktionale Anforderungen (Stufe 1 — ohne KI)

1. **Reine Hinweise (`⚠`), keine blinde Automatik:** Jede Fundstelle wird im nicht-modalen Lektorats-Dialog mit Kontext, Regelbegründung und Vorschlag angezeigt. Nutzer können gezielt springen, **einzeln übernehmen** oder für die aktuelle Sitzung **ignorieren**.
2. **Drei einzeln schaltbare Regel-Gruppen** (gespeichert via `ctx.load_config()` / `ctx.save_config()`):
   * **Eindeutige Konjunktionen:** Fehlendes Komma vor *weil, obwohl, obgleich, obschon, dass, sodass, zumal, sondern, jedoch, wenngleich, nachdem, bevor, sobald*.
   * **Infinitivgruppen:** Fehlendes Komma vor *um … zu*, *ohne … zu*, *statt … zu*, *anstatt … zu*, *außer … zu*, sofern im selben Satz tatsächlich eine `zu`-Infinitivkonstruktion folgt.
   * **Kleinschreibung am Satzanfang:** Hinweis bei kleingeschriebenem Wort direkt nach `.`, `!` oder `?` im Fließtext.
3. **Falschmeldungs-Schutz (80/20-Qualität):**
   * Kein Komma-Hinweis am Satz-/Absatzanfang oder nach `,`, `;`, `:`, `–`, `—`, `(`, `[`, `„`, `»`, `«`, `"`, `…`.
   * Kein Komma-Hinweis nach typischen Bindungen/Verstärkern (*und weil*, *oder dass*, *aber obwohl*, *nur weil*, *nicht weil*, *auch weil*, *gerade weil*, *erst nachdem*, *kurz bevor*, *sobald*, *nicht nur …, sondern* korrekt behandeln etc.).
   * Keine Infinitiv-Meldung bei rein präpositionalem *um*/*ohne*/*statt* ohne folgendes `zu` (z. B. *„um 18 Uhr“*, *„ohne Grund“*).
   * Keine Satzanfangs-Meldung nach typischen deutschen Abkürzungen (`z. B.`, `u. a.`, `d. h.`, `u. s. w.`, `usw.`, `etc.`, `bzw.`, `ca.`, `vgl.`, `S.`, `Nr.`, `Bd.`, `Abb.`, `Tab.`, `Anm.`, `Kap.`, `Art.`, `Abs.`, `Dr.`, `Prof.`, `geb.`, `gest.`, `Jh.`, `v. Chr.`, `n. Chr.`, `Mio.`, `Mrd.`, `ff.`) sowie nach Ordinal-/Datumszahlen (`12. Mai`, `3. Kapitel`) oder Auslassungspunkten (`…`).
4. **Schutz fremder Djot-Bereiche (Verfassung Artikel 6):**
   * YAML-Frontmatter, Codeblöcke, Inline-Code, `{...}`-Attribute, `{% ... %}`-Notizen, Markdown-/Djot-Linkziele, URLs, Überschriftenzeilen (`# …`), Container-Begrenzer (`::: …`), Fußnoten-Definitionen (`[^1]:`) und Tabellenzeilen (`| … |`) werden längentreu maskiert und niemals verändert.
5. **Saubere Plugin-Hygiene:**
   * Live-Markierungen im Editor (`ctx.set_highlights`), sauberes Schließen & Entfernen der Markierungen bei Dialog-Ende und `ctx.on_unload(...)`.

---

## 3. Akzeptanzkriterien

1. Fehlende Kommas vor `weil`, `obwohl`, `dass`, `sondern`, `jedoch` sowie vor `um … zu` / `ohne … zu` werden als `⚠`-Hinweise erkannt und lassen sich per Klick punktgenau korrigieren.
2. Korrekte Stellen (*„…, weil“*, *„nur weil“*, *„um 18 Uhr“*, *„z. B. hier“*, *„am 12. Mai“*) erzeugen **keine** Falschmeldung.
3. Djot-Sonderbereiche (YAML, Code, `{...}`, `{% ... %}`, `# Überschrift`, URLs) bleiben vollständig unangetastet.
4. Beim Schließen des Dialogs oder Neuladen der Plugins bleiben keine Fenster-Leichen oder Editor-Highlights zurück.

---

## 4. Nicht-Ziele (Parkplatz — Stufe 2)

* **Lokales KI-Lektorat via Ollama (`localhost:11434`)** inkl. striktem Python-Diff-Filter (bewusst auf später verschoben).
* Optionale Live-Tipp-Automatik in `core/typography.py` (bewusst im Hinweis-Dialog gekapselt, kein Eingriff beim Tippen).
