# Spec 017 — Formel-Werkstatt (`plugins/formel_werkstatt.py`)

## 1. Ziel & Motivation
SchreibmaschinePY unterstützt mathematische Formeln bereits syntaktisch im Djot-Highlighter (`` $`…` `` und `` $$`…` ``) sowie im Pandoc/Typst-Export. Für Autorinnen und Autoren von Sachbüchern, Lehrmaterialien, technischen Dokumentationen oder naturwissenschaftlichen Beiträgen fehlt jedoch ein komfortabler **Formel-Editor mit Baukasten und Live-Vorschau**, der:
* häufige mathematische, physikalische und chemische Strukturen per Klick zusammenbaut,
* das Ergebnis sofort typografisch gerendert (100 % offline über Typst) anzeigt,
* nahtlos in **PDF (Typst), HTML/ePub (MathML) und Word/ODT (OMML)** exportiert,
* bestehende Formeln im Manuskript per Doppelklick wieder bearbeitbar macht.

## 2. Grundprinzipien & Syntax (Plaintext-First)
* **Standardformat bleibt natives Djot-Math (LaTeX-Syntax):**
  * Inline-Formel: `` $`E = m c^2` ``
  * Abgesetzte Formel: `` $$`\int_0^\infty e^{-x^2}\,\mathrm{d}x = \frac{\sqrt{\pi}}{2}` ``
  * **Vorteil:** Funktioniert ohne Plugin-Lock-in in Pandoc → Typst, HTML/ePub, DOCX, ODT und LaTeX.
* **Nummerierte Gleichungen mit Querverweis-Label (optional):**
  * Sauberer Djot-Div-Block `::: formel {#eq-energie beschreibung="Masse-Energie-Äquivalenz"}` (mit LaTeX- oder optional Typst-Math-Inhalt) oder Attribut `{#eq-energie}` direkt an einer abgesetzten Formel.
  * Im Typst-PDF-Export als echte nummerierte Gleichung `(1)`, `(2)` (optional mit `Gl. 1` / Referenzierbarkeit `@eq-energie`) und sauberem Fallback für HTML/ePub/DOCX.
* **Optionaler Experten-Modus „Typst-Math“:**
  * Wer Typst-eigene Mathe-Syntax bevorzugt (z. B. `integral_0^infinity e^(-x^2) dif x`), kann im Dialog auf *Typst-Math* umschalten (`::: formel {syntax=typst}`). Standard bleibt *LaTeX / Djot-Math* für maximale Format-Portabilität.

## 3. Funktionsumfang & User Stories
1. **Formel-Dialog (Baukasten + Live-Vorschau):**
   * Erreichbar über Befehlspalette (`Strg+P`), Kontextmenü, Tastenkürzel (`Strg+Alt+F`) sowie optionalen Schnell-Button im Schreiben-Panel (ergänzt/erweitert den vorhandenen `Formel $`…``-Workflow, ohne `ui/` hart ans Plugin zu koppeln).
   * **Reiter / Baustein-Palette:**
     * *Basis:* Bruch (`\frac{}{}`), Wurzel (`\sqrt{}` / `\sqrt[n]{}`), Hoch-/Tiefstellung (`^{}`, `_{}`), Klammern (`\left( … \right)`), Betrag, Vektorpfeil.
     * *Analysis & Algebra:* Summe (`\sum`), Produkt (`\prod`), Integral (`\int`), Grenzwert (`\lim`), Ableitung (`\frac{\mathrm{d}}{\mathrm{d}x}`), Partielle Ableitung (`\partial`), Matrizen (`pmatrix`, `bmatrix`), Fallunterscheidung (`cases`), Ausgerichtete Mehrzeilen-Gleichung (`aligned`).
     * *Griechisch & Symbole:* Häufigste Klein-/Großbuchstaben (`\alpha`–`\omega`, `\Delta`, `\Sigma`, `\Omega`), Operatoren (`\pm`, `\cdot`, `\times`, `\approx`, `\neq`, `\le`, `\ge`, `\infty`, `\Rightarrow`, `\leftrightarrow`).
     * *Physik & Chemie:* Einheiten (`\mathrm{m/s^2}`, `\mathrm{kJ/mol}`), Reaktionspfeile (`\rightarrow`, `\rightleftharpoons`), Summenformeln/Isotope (`\mathrm{H_2O}`, `^{14}_{6}\mathrm{C}`).
   * **Live-Vorschau (100 % offline, entprellt ~350 ms):**
     * Rendert die eingegebene Formel im Hintergrund (`ctx.run_background`) über lokales Typst (bei LaTeX-Syntax über Pandoc→Typst-Mini-Konvertierung oder einen kompakten Python-LaTeX→Typst-Vorschau-Übersetzer für sofortiges Feedback ohne Pandoc-Latenz) als gestochen scharfes SVG in `QSvgWidget`.
     * Bei fehlendem Typst: sauberer, verständlicher Hinweis ohne Absturz; Einfügen bleibt voll nutzbar.
   * **Darstellungsart:**
     * *Inline im Fließtext* (`` $`…` ``)
     * *Abgesetzt / zentriert* (`` $$`…` ``)
     * *Nummerierte Gleichung* (`::: formel {#eq-...}`) mit optionalem Label und kurzer Erläuterung/Legende.
2. **Interaktives Bearbeiten & Hover-Vorschau:**
   * `::: formel`-Blöcke werden über `ctx.register_capsule_provider` als aufgeräumte Kapseln dargestellt (`∑ Formel (eq-energie)`).
   * Doppelklick / Strg+Klick (`ctx.register_element_handler`) öffnet den Block mit vorbefülltem Formeltext und Einstellungen im Formel-Dialog.
   * Hover-Tooltip (`ctx.register_hover_provider`) zeigt die Formel-Vorschau bzw. den kompakten Formeltext.
3. **Eigene Favoriten / Vorlagen:**
   * Nutzer können häufig genutzte eigene Formeln in der Plugin-Konfiguration merken (`load_config`/`save_config`).

## 4. Akzeptanzkriterien
* Neue Inline-, Block- und nummerierte Formeln lassen sich ohne Hand-Syntax einfügen und nach PDF (Typst), HTML/ePub und DOCX exportieren.
* Die Live-Vorschau im Dialog blockiert niemals die UI und zeigt Syntaxfehler als ruhigen Statushinweis statt mit Fehler-Popups.
* Ohne installiertes Typst oder bei deaktiviertem Plugin bleibt die Hauptanwendung vollständig stabil (Art. 5).
* Live-Reload des Plugins schließt offene Dialoge sauber über `ctx.on_unload(...)` (Art. 6).

## 5. Randfälle & Verfassungsprüfung
* **Art. 1 (Plaintext-First):** Standardmäßig reines Djot-Math (`` $`…` `` / `` $$`…` ``) bzw. lesbares `::: formel`.
* **Art. 2 (100 % Offline):** Keine Web-CDN-Abhängigkeit (kein MathJax/KaTeX-CDN).
* **Art. 3 (Schlanker Nuitka-Kern):** Keine neuen Python-Pakete (`sympy`, `matplotlib` o. Ä. sind tabu); nutzt ausschließlich PySide6 (`QtSvg`), Python-Stdlib sowie lokales Typst/Pandoc.
* **Art. 6 (Text-Integrität):** Export-Preprocessor mit fester Priorität (`priority=40`), maskiert Codeblöcke.
* **Art. 7 (Typst-Robustheit):** Nummerierte Gleichungen funktionieren in allen Vorlagen (`buch_druck.typ`, `buch_jahrbuch.typ`, `buch_artikel_a4.typ`, `brief_*.typ`), ohne `unknown variable`-Fehler.
