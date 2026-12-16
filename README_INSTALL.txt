========================================================================
  SchreibmaschinePY - Erste Schritte & Hinweise zu Drittanbietern
========================================================================

Vielen Dank fuer die Installation von SchreibmaschinePY!

1. ERSTE SCHRITTE
-----------------
* Hilfe & Djot-Spickzettel: Taste F1
* Befehlspalette oeffnen:   Strg + P
* Programmeinstellungen:    Strg + Komma (Strg+,)
* Fokus- / Schreibmodus:    F8 / F9

2. ZUSATZPROGRAMME (EXPORT & IMPORT)
------------------------------------
Fuer den Export nach Word (.docx), ePub, HTML, Buch-PDF oder DIN-5008-Briefe
nutzt SchreibmaschinePY die kostenlosen Werkzeuge Pandoc und Typst (sowie
optional LaTeX/MiKTeX).

Falls du diese Werkzeuge noch nicht installiert hast, kannst du sie jederzeit
ueber den Startmenue-Eintrag "Zusatzprogramme einrichten" (bzw. ueber die
Datei "Zusatzprogramme_installieren.cmd" im Programmordner) nachinstallieren.

Pruefe danach in SchreibmaschinePY unter:
  Strg + Komma -> Reiter "Externe Programme" -> "Automatisch im System suchen"

3. VERWENDETE OPEN-SOURCE-BIBLIOTHEKEN & DRITTANBIETER
------------------------------------------------------
SchreibmaschinePY baut auf hervorragender Open-Source-Software auf:

* Python 3.14 (PSF License)
* PySide6 / Qt for Python (LGPLv3) inkl. Qt Multimedia / FFmpeg (LGPLv2.1+)
* PyYAML (MIT License)
* spylls - Hunspell-Rechtschreibpruefung in Python (MPL-2.0)
* OpenThesaurus - Deutsches Synonymwoerterbuch (LGPL, siehe assets\dicts\LICENSE.txt)
* Hunspell-Woerterbuecher (siehe assets\dicts\)

Optionale externe Werkzeuge (nicht im Paket enthalten, separat vom Nutzer bezogen):
* Pandoc (GPLv2+)       - https://pandoc.org
* Typst (Apache 2.0)    - https://typst.app
* MiKTeX / LaTeX        - https://miktex.org
* Ghostscript (AGPL v3) - https://ghostscript.com (PDF/X-Druckvorstufe & E-Book-Korrektur-PDF)
* FFmpeg / whisper.cpp  - Optional fuer das Offline-Diktat-Plugin (Download direkt im Plugin)

4. HAFTUNGSAUSSCHLUSS
---------------------
Die Software wird ohne jede Gewaehrleistung ("AS IS") bereitgestellt.
Erstelle bei wichtigen Buchprojekten regelmaessig eigene Sicherungskopien.