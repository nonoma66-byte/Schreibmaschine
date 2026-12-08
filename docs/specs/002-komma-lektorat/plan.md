# Plan 002: Technische Architektur `plugins/komma_lektorat.py`

* **Spec:** `docs/specs/002-komma-lektorat/spec.md`
* **Verfassungs-Check:** Artikel 1 (kein Text-Müll), Artikel 2 (100 % offline), Artikel 3 (nur Stdlib + PySide6), Artikel 5 (reines Plugin über `AppContext`), Artikel 6 (längentreue Djot-Maskierung, nur `⚠`-Hinweise mit Vorschau, `ctx.on_unload(...)`).

---

## 1. Modulaufbau (`plugins/komma_lektorat.py`)

Das Plugin bleibt eine einzelne, eigenständige `.py`-Datei unter `plugins/` (`category = "Lektorat"`):

1. **Maskierung (`_mask_protected_ranges(text: str) -> str`):**
   * Ersetzt geschützte Djot-Bereiche (YAML-Kopf, Codeblöcke, `{% ... %}`, Inline-Code, `{...}`, Linkziele, URLs, Überschriftenzeilen, `:::`-Zeilen, Tabellenzeilen, Trennlinien) durch längentreue Platzhalter (`\x00`, Zeilenumbrüche bleiben erhalten), damit Zeichen-Offsets 1:1 zum Originaltext passen.
2. **Reine Analyse-Engine (ohne Qt, direkt unit-testbar):**
   * Dataclass `CommaHint(rule_id, category, start, end, original, replacement, line, reason, context)`
   * `analyze_text(text: str, config: dict[str, bool] | None = None) -> list[CommaHint]`
   * Regel-Funktionen:
     * `_find_conjunction_commas(text, masked)`
     * `_find_infinitive_commas(text, masked)`
     * `_find_sentence_start_caps(text, masked)`
   * Deterministisch nach `start`-Offset sortiert und überlappungsfrei dedupliziert.
3. **Nicht-modaler Hinweis-Dialog (`KommaLektoratDialog`):**
   * Regel-Checkboxen (sofort über `ctx.save_config(...)` persistiert)
   * Trefferliste (`⚠ Z. <nr> [Kategorie]: „<original>“ → „<replacement>“ — <Begründung>`)
   * Aktionen: *Neu prüfen*, *Hinweis übernehmen*, *Ignorieren (Sitzung)*, *Schließen* (bewusst kein blindes „Alle ungeprüft ersetzen“ als Standard, sondern kontrollierte Einzel-Übernahme mit optionaler Bestätigung)
   * Live-Highlights im Editor via `ctx.set_highlights(ranges, color)` + Aufräumen bei `closeEvent` & `ctx.on_unload(...)`.
4. **Plugin-Registrierung (`register(ctx)`):**
   * Befehl *„Komma- & Satzanfang-Hinweise (⚠)…“* im Menü `Plugins → Lektorat` und Befehlspalette (`Strg+P`).
   * Platzhalter-Struktur sauber genug, um später optional einen Tab „KI-Filter (Ollama)“ nachzurüsten, ohne die Analyse-Engine umzubauen.

---

## 2. Betroffene Dateien

| Datei | Änderung |
| :--- | :--- |
| `plugins/komma_lektorat.py` *(neu)* | Eigenständiges Lektorats-Plugin (Stufe 1: 80/20 ohne KI) |
| `tests/test_komma_lektorat.py` *(lokal)* | Unit-Tests für Regeln, Falschmeldungs-Filter, Djot-Maskierung & Qt-Dialog |
| `docs/CODE_REFERENZ.md` | Optional nachziehen, wenn gewünscht |
