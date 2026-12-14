# Plan 012: Zentraler Ressourcen-Downloader (mit SHA-256-Prüfung)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **GitHub-Issue:** `#1`
* **Ziel-Release:** v5.2.0
* **Architektur-Leitplanken:** Verfassung Artikel 2, 3, 4, 5, 8, 9 (`constitution.md`)

---

## 1. Architektur-Übersicht

```text
core/downloader.py  (reine Stdlib: urllib, hashlib, zipfile, tempfile, xml)
  ├── ResourceEntry / ResourceSpec (Katalog: dicts, openthesaurus, csl, icc)
  ├── DEFAULT_RESOURCE_URLS & DEFAULT_RESOURCE_SHA256 (gepinnte GitHub-Commits + ECI-Archive)
  ├── verify_sha256(data/path, expected_hex) -> (ok, actual_hex)
  ├── validate_resource_bytes(kind, data)    -> XML / ICC-CMYK / ZIP / Text-Prüfung
  ├── download_resource(...)                 -> Stream mit Progress-Callback, Cancel-Check,
  │                                             SHA-256-Check, Zip-Slip-freies Entpacken,
  │                                             atomares os.replace()
  └── custom_csl_download(...)               -> freie .csl-URL direkt in %APPDATA%/.../csl/

ui/resource_downloader_dialog.py  (PySide6, Theme-konform)
  ├── DownloadWorker (QThread mit Progress-Signal & Cancel-Flag)
  ├── ResourceDownloaderDialog (Reiter/Filter: Wörterbücher | OpenThesaurus | CSL | ECI-ICC)
  │   ├── Status (✓ Installiert / Fehlt), SHA-256-Status-Badge
  │   ├── Editierbare URL + optionales SHA-256-Feld pro Ressource
  │   ├── "Herunterladen", "Standard wiederherstellen", "Zielordner öffnen"
  │   └── Freie CSL-URL-Zeile (im CSL-Reiter)
  └── Convenience-Funktion open_resource_downloader(parent, settings, category=..., theme=...)
```

---

## 2. Betroffene Dateien & Änderungen

### 2.1 Kern-Downloader & Einstellungen
1. **`core/downloader.py`** *(neu)*
   * Gepinnte, geprüfte Standard-URLs und echte SHA-256-Prüfsummen:
     * **Hunspell-Wörterbücher** (Ziel: `get_user_data_dir() / "dicts"`):
       * `dict_de_DE` (`de_DE.dic` + `de_DE.aff` aus `LibreOffice/dictionaries`, gepinnter Commit + SHA-256)
       * `dict_en_GB` (`en_GB.dic` + `en_GB.aff` aus `LibreOffice/dictionaries`, gepinnter Commit + SHA-256)
       * `dict_fr_FR` (`fr_FR.dic` + `fr_FR.aff` aus `LibreOffice/dictionaries/fr_FR/dictionaries/fr.*`, gepinnter Commit + SHA-256)
     * **OpenThesaurus** (Ziel: `get_user_data_dir() / "dicts" / "openthesaurus.txt"`):
       * `openthesaurus_zip` (`https://www.openthesaurus.de/export/OpenThesaurus-Textversion.zip`, täglich generiert → `expected_sha256 = ""`, strenge ZIP- + Text-Validierung + Anzeige der berechneten SHA-256)
     * **CSL-Zitierstile** (Ziel: `get_user_data_dir() / "csl"`):
       * `csl_deutsche_sprache` (`deutsche-sprache.csl`, gepinnter Commit + SHA-256)
       * `csl_rgk_dai` (`deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl`, gepinnter Commit + SHA-256)
       * `csl_apa` (`apa.csl`, gepinnter Commit + SHA-256)
       * `csl_chicago` (`chicago-notes-bibliography.csl`, gepinnter Commit + SHA-256)
     * **ECI-ICC-Farbprofile** (Ziel: `get_user_data_dir() / "icc"`):
       * `eci_offset_2009_zip` (`https://www.eci.org/lib/exe/eci_offset_2009.zip`, SHA-256 `e4537702…`)
       * `eci_pso_coated_v3_zip` (`https://www.eci.org/lib/exe/pso-coated_v3.zip`, SHA-256 `5c8ed32d…`)
       * `eci_pso_uncoated_v3_zip` (`https://www.eci.org/lib/exe/pso-uncoated_v3_fogra52.zip`, SHA-256 `644cabd6…`)
   * Sicherheitsregeln:
     * Nur `http://` und `https://` erlaubt.
     * Wenn der Nutzer eine URL gegenüber dem Standard ändert und keinen eigenen SHA-256 einträgt, wird der alte Standard-Hash nicht fälschlich erzwungen (aber der berechnete Hash klar angezeigt); bei unveränderter Standard-URL oder explizit gesetztem Benutzer-Hash ist die SHA-256-Prüfung **hart verpflichtend** (Abbruch bei Abweichung!).
     * Flaches, Zip-Slip-sicheres Entpacken (nur zulässige Endungen `.txt`/`.icc`/`.icm`/`.dic`/`.aff`, `Path(name).name`, Containment-Check).
     * Atomares Schreiben über `.tmp` + `os.replace()`.
2. **`core/settings.py`**
   * Neue Felder in `AppSettings`:
     * `resource_urls: dict[str, str]` (nur Abweichungen oder volle Map, defensiv geladen & in `to_dict()` gespeichert),
     * `resource_sha256: dict[str, str]` (optionale benutzerdefinierte SHA-256-Overrides für eigene Intranet-Spiegel).
3. **`core/exporter.py`**
   * `USER_CSL_DIR` bzw. dynamisches `get_user_data_dir() / "csl"` in `list_available_csl_files(...)` und `resolve_csl_path(...)` vor `assets/csl/` und `assets/templates/` aufnehmen (Portable-sicher!).
4. **`core/spellchecker.py`**
   * Neue Methode `reload_dictionaries()`: aktualisiert `_dict_dirs = get_dict_dirs()`, leert die gecachten Dictionaries (`_dictionaries.clear()`) und scannt erneut (`_discover_dictionaries()`), damit frisch geladene `.dic`/`.aff`-Dateien sofort ohne Neustart wirken.

### 2.2 Benutzeroberfläche & Integrationen
5. **`ui/resource_downloader_dialog.py`** *(neu)*
   * Theme-konformer Dialog (`button_bg`/`input_bg`/`input_fg`) mit 4 Kategorien-Reitern (*Wörterbücher*, *OpenThesaurus*, *Zitierstile (CSL)*, *Druck-Farbprofile (ECI-ICC)*), Live-Status, SHA-256-Badge, Fortschrittsbalken, Abbrechen-Button, aufklappbarer URL-/SHA-256-Bearbeitung pro Eintrag, „Standard wiederherstellen“ und „Zielordner öffnen“.
   * Im CSL-Reiter zusätzlich eine kompakte Zeile **„Eigene .csl-URL direkt laden“** (URL + optionaler SHA-256 + Laden).
6. **`ui/main_window.py`**
   * Menüpunkt **Extras → Zusatz-Ressourcen herunterladen…** (plus Befehlspalette `Strg+P`); ruft nach erfolgreichem Download bei Bedarf `editor.spellchecker.reload_dictionaries()` + Rehighlight auf.
7. **`ui/settings_dialog.py`**
   * Im Tab *Wörterbücher*: Button **„Wörterbücher herunterladen…“**, der `ResourceDownloaderDialog(initial_category="dicts")` öffnet und anschließend `self.installed_dicts` sowie die Tabellen-Dropdowns sofort aktualisiert.
8. **`ui/export_dialog.py`**
   * Im Tab *Typografie & Quellen*: Button **„+ Stil laden…“** direkt neben `self.csl_combo`, der `ResourceDownloaderDialog(initial_category="csl")` öffnet und das CSL-Dropdown danach automatisch neu lädt (mit direkter Vorauswahl des neu geladenen Stils).
9. **`plugins/openthesaurus.py`**
   * Fehlt `openthesaurus.txt`, bietet das Plugin sowohl im Dialog als auch im Hinweis direkt den Button **„OpenThesaurus herunterladen…“** (öffnet `ResourceDownloaderDialog(initial_category="openthesaurus")` und lädt den Index anschließend automatisch neu!).
10. **`plugins/druckvorstufe.py`**
    * `ECI_DOWNLOAD_URL` auf die echte Download-Liste `https://www.eci.org/doku.php_id=de_downloads.html` aktualisieren + Button **„ECI-Profile direkt laden…“** ergänzen (öffnet `ResourceDownloaderDialog(initial_category="icc")` und aktualisiert danach sofort das ICC-Dropdown!).

---

## 3. Nuitka-, Sicherheits- & Risiko-Prüfpunkte
* **Null neue `pip`-Abhängigkeiten** (reine Stdlib `urllib`, `hashlib`, `zipfile`, `xml.etree.ElementTree`, `tempfile` + PySide6).
* **SHA-256-Integrität:** Alle gepinnten Standard-Ressourcen (Wörterbücher, CSL, ECI-ICC) werden vor dem Speichern hart gegen ihre SHA-256 geprüft.
* **Offline-Testbarkeit:** Alle Unit- & UI-Tests in `tests/test_spec012_downloader.py` arbeiten gegen einen lokalen In-Process-HTTP-Server (`http.server.ThreadingHTTPServer` auf `127.0.0.1:0`) — 100 % deterministisch, blitzschnell und komplett offline!
