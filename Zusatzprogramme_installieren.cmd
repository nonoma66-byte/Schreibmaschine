@echo off
chcp 65001 >nul
setlocal

title SchreibmaschinePY - Zusatzprogramme einrichten

set "CHOSEN_COUNT=0"
set "ERROR_COUNT=0"

echo ================================================================
echo   SchreibmaschinePY - Zusatzprogramme sicher einrichten
echo ================================================================
echo.
echo WILLKOMMEN!
echo Dieses kleine Hilfsprogramm installiert auf Wunsch die kostenlosen
echo Zusatzwerkzeuge, die SchreibmaschinePY fuer den Export (z. B. PDF,
echo Word, ePub oder DIN-Briefe) benoetigt.
echo.
echo WICHTIG ZU WISSEN:
echo  * Es wird NICHTS ohne deine Zustimmung installiert.
echo  * Bei jedem Programm kannst du einzeln "J" (Ja) oder "N" (Nein) waehlen.
echo  * Alles wird sicher in deinem Benutzerkonto installiert (kein Admin noetig).
echo  * Bereits installierte Programme werden automatisch erkannt.
echo  * Du kannst dieses Fenster jederzeit einfach schliessen.
echo.
echo UEBERSICHT DER PROGRAMME:
echo  1. Pandoc      [EMPFOHLEN] : Fuer Word (.docx), ePub, HTML und Import
echo  2. Typst       [EMPFOHLEN] : Fuer schoene Buch-PDFs und DIN-5008-Briefe
echo  3. MiKTeX      [OPTIONAL]  : Nur fuer LaTeX-PDF (sehr gross, meist nicht noetig)
echo  4. Ghostscript [OPTIONAL]  : Fuer Druckerei-PDF/X-3 / X-4 (CMYK & Beschnitt)
echo  5. FFmpeg      [OPTIONAL]  : Fuer MP3/M4A-Transkription & Sprachfilter (Whisper)
echo.
echo ================================================================
echo Bitte zum Starten eine beliebige Taste druecken...
pause >nul
cls

:: Pruefen, ob winget verfuegbar ist
where winget >nul 2>&1
if errorlevel 1 (
    echo ================================================================
    echo [FEHLER] Das Windows-Installationswerkzeug "winget" fehlt.
    echo ================================================================
    echo Bitte oeffne den Microsoft Store, suche nach "App-Installer"
    echo und aktualisiere bzw. installiere ihn. Starte dieses Skript danach
    echo einfach noch einmal.
    echo.
    echo Bitte zum Beenden eine beliebige Taste druecken...
    pause >nul
    exit /b 1
)

:: ================================================================
:: 1. PANDOC (EMPFOHLEN)
:: ================================================================
echo ================================================================
echo [1/5] Pandoc   *** EMPFOHLEN ***
echo       Wofuer: Export nach Word (.docx), ePub, HTML sowie Datei-Import
echo ================================================================
set "PANDOC_OK=0"
pandoc --version >nul 2>&1
if not errorlevel 1 set "PANDOC_OK=1"

if "%PANDOC_OK%"=="1" (
    echo [HINWEIS] Pandoc ist auf diesem PC BEREITS INSTALLIERT!
    echo           Normalerweise kannst du hier einfach "N" druecken.
	echo.
	echo           Unter Umständen ist jedoch die Version zu alt um das 
	echo           Djot-Datenformat zu erkennen.
	echo           Bei Fehlermeldungen im Export dises Skript noch einmal laufen lassen um Pandoc gezielt nachzuinstallieren.
    echo.
    choice /C JN /N /M "Pandoc trotzdem pruefen/aktualisieren? (J = Ja / N = Ueberspringen): "
) else (
    echo [STATUS]  Noch nicht installiert.
    echo.
    choice /C JN /N /M "Pandoc jetzt installieren? (J = Ja / N = Nein): "
)

if errorlevel 2 (
    echo -- Pandoc uebersprungen.
) else (
    call :install_pkg "Pandoc" "JohnMacFarlane.Pandoc"
)
echo.

:: ================================================================
:: 2. TYPST (EMPFOHLEN)
:: ================================================================
echo ================================================================
echo [2/5] Typst    *** EMPFOHLEN ***
echo       Wofuer: Schneller Buch-PDF-Export und DIN-5008-Briefe
echo ================================================================
set "TYPST_OK=0"
typst --version >nul 2>&1
if not errorlevel 1 set "TYPST_OK=1"

if "%TYPST_OK%"=="1" (
    echo [HINWEIS] Typst ist auf diesem PC BEREITS INSTALLIERT!
    echo           Normalerweise kannst du hier einfach "N" druecken.
    echo.
    choice /C JN /N /M "Typst trotzdem pruefen/aktualisieren? (J = Ja / N = Ueberspringen): "
) else (
    echo [STATUS]  Noch nicht installiert.
    echo.
    choice /C JN /N /M "Typst jetzt installieren? (J = Ja / N = Nein): "
)

if errorlevel 2 (
    echo -- Typst uebersprungen.
) else (
    call :install_pkg "Typst" "Typst.Typst"
)
echo.

:: ================================================================
:: 3. LATEX / MIKTEX (OPTIONAL)
:: ================================================================
echo ================================================================
echo [3/5] LaTeX / MiKTeX   [ OPTIONAL - NUR FUER PROFIS ]
echo       Wofuer: Alternativer PDF-Export ueber LaTeX.
echo       ACHTUNG: Grosses Paket (~250 MB+) und fuer normale Nutzer
echo                NICHT erforderlich (Typst reicht fuer fast alle PDFs).
echo ================================================================
set "LATEX_OK=0"
xelatex --version >nul 2>&1
if not errorlevel 1 set "LATEX_OK=1"
if "%LATEX_OK%"=="0" (
    pdflatex --version >nul 2>&1
    if not errorlevel 1 set "LATEX_OK=1"
)

if "%LATEX_OK%"=="1" (
    echo [HINWEIS] Eine LaTeX-Installation ist BEREITS VORHANDEN!
    echo           Eine erneute Installation wird nicht empfohlen.
    echo.
    choice /C JN /N /M "MiKTeX trotzdem pruefen/aktualisieren? (J = Ja / N = Ueberspringen): "
) else (
    echo [STATUS]  Nicht installiert - optional.
    echo.
    choice /C JN /N /M "Optionales LaTeX (MiKTeX) wirklich installieren? (J = Ja / N = Nein): "
)

if errorlevel 2 (
    echo -- LaTeX / MiKTeX uebersprungen.
) else (
    call :install_pkg "MiKTeX" "MiKTeX.MiKTeX"
)
echo.

:: ================================================================
:: 4. GHOSTSCRIPT (OPTIONAL — DRUCKVORSTUFE PDF/X)
:: ================================================================
echo ================================================================
echo [4/5] Ghostscript   [ OPTIONAL - FUER DRUCKEREI-PDF/X ]
echo       Wofuer: Umwandlung von Buch-PDFs nach PDF/X-3 / X-1a / X-4
echo               inkl. CMYK-ICC-Profil, TrimBox und Beschnittzugabe
echo               (fuer das Plugin "Druckvorstufe (PDF/X)").
echo ================================================================
set "GS_OK=0"
gswin64c --version >nul 2>&1
if not errorlevel 1 set "GS_OK=1"
if "%GS_OK%"=="0" (
    gswin32c --version >nul 2>&1
    if not errorlevel 1 set "GS_OK=1"
)

if "%GS_OK%"=="1" (
    echo [HINWEIS] Ghostscript ist auf diesem PC BEREITS INSTALLIERT!
    echo           Normalerweise kannst du hier einfach "N" druecken.
    echo.
    choice /C JN /N /M "Ghostscript trotzdem pruefen/aktualisieren? (J = Ja / N = Ueberspringen): "
) else (
    echo [STATUS]  Nicht installiert - optional (nur fuer Druckvorstufe).
    echo.
    choice /C JN /N /M "Optionales Ghostscript jetzt installieren? (J = Ja / N = Nein): "
)

if errorlevel 2 (
    echo -- Ghostscript uebersprungen.
) else (
    call :install_pkg "Ghostscript" "ArtifexSoftware.Ghostscript"
)
echo.

:: ================================================================
:: 5. FFMPEG (OPTIONAL — AUDIO-TRANSKRIPTION / WHISPER)
:: ================================================================
echo ================================================================
echo [5/5] FFmpeg   [ OPTIONAL - FUER AUDIO-TRANSKRIPTION / WHISPER ]
echo       Wofuer: Umwandlung von MP3, M4A, Handy-Sprachmemos & Videos
echo               sowie schneller Sprachfilter und Pausenschnitt
echo               (fuer das Plugin "Offline-Diktat & Transkription").
echo ================================================================
set "FFMPEG_OK=0"
ffmpeg -version >nul 2>&1
if not errorlevel 1 set "FFMPEG_OK=1"

if "%FFMPEG_OK%"=="1" (
    echo [HINWEIS] FFmpeg ist auf diesem PC BEREITS INSTALLIERT!
    echo           Normalerweise kannst du hier einfach "N" druecken.
    echo.
    choice /C JN /N /M "FFmpeg trotzdem pruefen/aktualisieren? (J = Ja / N = Ueberspringen): "
) else (
    echo [STATUS]  Nicht installiert - optional (nur fuer MP3/M4A & Sprachfilter).
    echo.
    choice /C JN /N /M "Optionales FFmpeg jetzt installieren? (J = Ja / N = Nein): "
)

if errorlevel 2 (
    echo -- FFmpeg uebersprungen.
) else (
    call :install_pkg "FFmpeg" "Gyan.FFmpeg"
)
echo.

:: ================================================================
:: ABSCHLUSS & ERGEBNISMELDUNG
:: ================================================================
echo ================================================================
if "%ERROR_COUNT%"=="0" (
    if "%CHOSEN_COUNT%"=="0" (
        echo   Fertig! Es wurden keine neuen Komponenten gewaehlt.
    ) else (
        echo   Alle gewaehlten Komponenten wurden erfolgreich installiert!
    )
) else (
    echo   [ACHTUNG] Bei %ERROR_COUNT% Installationen ist ein Fehler aufgetreten!
    echo   Bitte pruefe die Meldungen weiter oben im Fenster.
)
echo ================================================================
echo.
if "%ERROR_COUNT%"=="0" (
    echo So pruefst du in SchreibmaschinePY, ob alles erkannt wurde:
    echo  1. SchreibmaschinePY starten - oder einmal neu starten
    echo  2. Strg + Komma druecken - Programmeinstellungen
    echo  3. Reiter "Externe Programme" oeffnen
    echo  4. Auf "Automatisch im System suchen" klicken
    echo.
)
echo Bitte zum Beenden eine beliebige Taste druecken...
pause >nul
endlocal
exit /b 0

:: ================================================================
:: HILFSROUTINE FUER WINGET-INSTALLATION
:: ================================================================
:install_pkg
set /a CHOSEN_COUNT+=1
echo -- Starte Installation von %~1...
winget install --id %~2 -e --scope user --accept-package-agreements --accept-source-agreements
if "%ERRORLEVEL%"=="0" (
    echo [OK] %~1 erfolgreich installiert.
) else if "%ERRORLEVEL%"=="-1978335189" (
    echo [OK] %~1 ist bereits auf dem neuesten Stand.
) else (
    echo [FEHLER] Bei %~1 ist ein Problem aufgetreten - Fehlercode: %ERRORLEVEL%
    set /a ERROR_COUNT+=1
)
exit /b 0