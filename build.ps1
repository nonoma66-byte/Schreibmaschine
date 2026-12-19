param(
    [switch]$Clean,
    [switch]$SkipNuitka,
    [switch]$SkipInstaller,
    [switch]$SkipZip
)

$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

# App-Version automatisch aus snap_config.ini auslesen (Fallback: 4.4.0.0)
$AppVersion = "4.4.0.0"
if (Test-Path "snap_config.ini") {
    $verMatch = Select-String -Path "snap_config.ini" -Pattern '^\s*version\s*=\s*(.+)$' | Select-Object -First 1
    if ($verMatch) {
        $AppVersion = $verMatch.Matches[0].Groups[1].Value.Trim()
    }
}

# Sicherstellen, dass __version__ in main.py mit snap_config.ini übereinstimmt
if (Test-Path "main.py") {
    $mainVerMatch = Select-String -Path "main.py" -Pattern '^\s*__version__\s*=\s*["'']([^"'']+)["'']' | Select-Object -First 1
    if ($mainVerMatch) {
        $MainVersion = $mainVerMatch.Matches[0].Groups[1].Value.Trim()
        if ($MainVersion -ne $AppVersion) {
            Write-Error "Versionskonflikt: snap_config.ini hat '$AppVersion', main.py hat '__version__ = `"$MainVersion`"'. Bitte angleichen."
            exit 1
        }
    } else {
        Write-Warning "Hinweis: Konnte __version__ in main.py nicht auslesen."
    }
}

Write-Host "=== SchreibmaschinePY Build-Pipeline (v$AppVersion) ===" -ForegroundColor Cyan

# 1. Optional: Alte Build-Ordner aufräumen
if ($Clean) {
    Write-Host "[1/4] Bereinige build_nuitka und dist_installer..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force "build_nuitka", "dist_installer", "nuitka-crash-report.xml" -ErrorAction SilentlyContinue
}

# 1b. Externe MIT-CLI-Binaries (cook2json.exe & optional taxolang.exe) für Installer & Portable bereitstellen
$AssetsBinDir = Join-Path $ProjectRoot "assets\bin"
New-Item -ItemType Directory -Force -Path $AssetsBinDir | Out-Null

$CookManifest = Join-Path $ProjectRoot "tools\cook2json\Cargo.toml"
$CookTargetExe = Join-Path $AssetsBinDir "cook2json.exe"
if ((Test-Path $CookManifest) -and ($Clean -or -not (Test-Path $CookTargetExe))) {
    if (Get-Command cargo -ErrorAction SilentlyContinue) {
        Write-Host "Baue cook2json.exe (Rust Release)..." -ForegroundColor Cyan
        cargo build --release --manifest-path $CookManifest
        if ($LASTEXITCODE -ne 0) {
            Write-Error "Build von tools\cook2json fehlgeschlagen (Exitcode $LASTEXITCODE)."
            exit $LASTEXITCODE
        }
        $BuiltCookExe = Join-Path $ProjectRoot "tools\cook2json\target\release\cook2json.exe"
        if (Test-Path $BuiltCookExe) {
            Copy-Item -Path $BuiltCookExe -Destination $CookTargetExe -Force
            Write-Host "Bereitgestellt: assets\bin\cook2json.exe" -ForegroundColor Green
        }
    } else {
        Write-Warning "cargo nicht gefunden – überspringe automatischen Build von cook2json.exe."
    }
}

$TaxoSiblingExe = Join-Path (Split-Path $ProjectRoot -Parent) "TaxoLang\target\release\taxo.exe"
$TaxoTargetExe = Join-Path $AssetsBinDir "taxolang.exe"
if (Test-Path $TaxoSiblingExe) {
    if ($Clean -or -not (Test-Path $TaxoTargetExe) -or ((Get-Item $TaxoSiblingExe).LastWriteTimeUtc -gt (Get-Item $TaxoTargetExe).LastWriteTimeUtc)) {
        Copy-Item -Path $TaxoSiblingExe -Destination $TaxoTargetExe -Force
        Write-Host "Übernommen aus Nachbarprojekt: assets\bin\taxolang.exe" -ForegroundColor Green
    }
}

# 2. Nuitka-Build
if (-not $SkipNuitka) {
    Write-Host "[2/4] Starte Nuitka-Kompilierung (--standalone, MSVC)..." -ForegroundColor Cyan

    $nuitkaArgs = @(
        "-m", "nuitka",
        "--standalone",
        "--msvc=latest",
        "--windows-console-mode=disable",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=sensible,multimedia",
        "--include-module=PySide6.QtSvg",
        "--include-module=core.mermaid_svg",
        "--include-module=core.chart_data",
        "--include-module=core.chart_svg",
        "--include-module=core.taxolang_engine",
        "--include-module=ui.taxo_card_editor",
        "--include-package=spylls",
        "--include-package=jinja2",
        "--include-package=djot_core",
        "--include-data-dir=assets=assets",
        "--output-dir=build_nuitka",
        "--output-filename=SchreibmaschinePY.exe"
    )

    # Optional: natives TaxoLang-PyO3-Modul mit in den Standalone-Build aufnehmen, falls installiert
    uv run --no-sync python -c "import taxolang" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $nuitkaArgs += "--include-package=taxolang"
        Write-Host "Natives Modul erkannt und eingebunden: taxolang" -ForegroundColor Green
    } else {
        Write-Host "Hinweis: Python-Modul 'taxolang' nicht installiert – Build nutzt CLI-Fallback (assets\bin\taxolang.exe)." -ForegroundColor Yellow
    }

    # Optional: natives Audio-Core-PyO3-Modul (speech + synth) mit in den Standalone-Build aufnehmen
    uv run --no-sync python -c "import audio_core" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $nuitkaArgs += "--include-package=audio_core"
        Write-Host "Natives Modul erkannt und eingebunden: audio_core" -ForegroundColor Green
    } else {
        Write-Host "Hinweis: Python-Modul 'audio_core' nicht installiert – Build nutzt FFmpeg-/Python-Fallback." -ForegroundColor Yellow
    }

    if (Test-Path "assets\app.ico") {
        $nuitkaArgs += "--windows-icon-from-ico=assets\app.ico"
    }

    $nuitkaArgs += "main.py"

    uv run --no-sync python @nuitkaArgs

    if ($LASTEXITCODE -ne 0) {
        Write-Error "Nuitka-Build fehlgeschlagen (Exitcode $LASTEXITCODE)."
        exit $LASTEXITCODE
    }

    Write-Host "Nuitka-Build erfolgreich abgeschlossen." -ForegroundColor Green
} else {
    Write-Host "[2/4] Nuitka-Build übersprungen (-SkipNuitka)." -ForegroundColor Yellow
}

# Plugins sauber in den dist-Ordner kopieren (ohne __pycache__), auch bei -SkipNuitka
$DistPlugins = Join-Path $ProjectRoot "build_nuitka\main.dist\plugins"
if ((Test-Path "plugins") -and (Test-Path "build_nuitka\main.dist")) {
    Write-Host "Kopiere Plugins nach $DistPlugins..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $DistPlugins | Out-Null
    Get-ChildItem -Path "plugins" -File | Where-Object {
        $_.Extension -in @(".py", ".pyc") -and (-not $_.Name.StartsWith("_"))
    } | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination $DistPlugins -Force
    }
}

# Externe MIT-CLI-Binaries (cook2json.exe, taxolang.exe) explizit in dist\assets\bin kopieren,
# da Nuitka .exe-Dateien bei --include-data-dir standardmäßig herausfiltert.
$DistBinDir = Join-Path $ProjectRoot "build_nuitka\main.dist\assets\bin"
if (Test-Path $AssetsBinDir) {
    New-Item -ItemType Directory -Force -Path $DistBinDir | Out-Null
    $copiedBins = 0
    Get-ChildItem -Path $AssetsBinDir -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Extension -ieq ".exe"
    } | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination $DistBinDir -Force
        Write-Host "MIT-Binary in Build übernommen: assets\bin\$($_.Name)" -ForegroundColor Green
        $copiedBins++
    }
    if ($copiedBins -eq 0) {
        Write-Warning "Keine .exe-Binaries in $AssetsBinDir gefunden."
    }
}

# Private lokale Profildateien aus der Build-Ausgabe entfernen (Datenschutz)
$DistAssetsDir = Join-Path $ProjectRoot "build_nuitka\main.dist\assets"
foreach ($privFile in @("sender_profiles.json", "footer_profiles.json", "settings.json", "regex_patterns.json", "plugins_config.json")) {
    $privPath = Join-Path $DistAssetsDir $privFile
    if (Test-Path $privPath) {
        Remove-Item -Path $privPath -Force
        Write-Host "Private Datei aus Build entfernt: assets\$privFile" -ForegroundColor Yellow
    }
}

# Wörterbuch- und Thesaurus-Dateien aus der Build-Ausgabe entfernen (Ordner assets\dicts bleibt bestehen)
$DistDicts = Join-Path $ProjectRoot "build_nuitka\main.dist\assets\dicts"
if (Test-Path $DistDicts) {
    $removedCount = 0
    Get-ChildItem -Path $DistDicts -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Extension -in @(".dic", ".aff") -or $_.Name -ieq "openthesaurus.txt"
    } | ForEach-Object {
        Remove-Item -Path $_.FullName -Force
        $removedCount++
    }
    Write-Host "Wörterbuchdateien aus Build entfernt ($removedCount Dateien): $DistDicts" -ForegroundColor Yellow
}

# Fremdlizenzierte ICC-Farbprofile (z. B. ECI) aus der Build-Ausgabe entfernen (Datenschutz & Lizenz)
$DistIcc = Join-Path $ProjectRoot "build_nuitka\main.dist\assets\icc"
if (Test-Path $DistIcc) {
    Get-ChildItem -Path $DistIcc -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Extension -in @(".icc", ".icm")
    } | Remove-Item -Force
}

# Lokale Whisper-Binaries / GGML-Modelle niemals mit in den Build packen
$DistWhisper = Join-Path $ProjectRoot "build_nuitka\main.dist\assets\whisper"
if (Test-Path $DistWhisper) {
    Remove-Item -Path $DistWhisper -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Whisper-Cache aus Build entfernt: $DistWhisper" -ForegroundColor Yellow
}

# Ausgeschlossene CSL-Dateien aus dem Build entfernen (stadtarchiv.csl bleibt erhalten)
$DistCslDir = Join-Path $ProjectRoot "build_nuitka\main.dist\assets\csl"
$ExcludedCslFiles = @(
    "deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl",
    "deutsche-sprache.csl"
)
if (Test-Path $DistCslDir) {
    foreach ($cslName in $ExcludedCslFiles) {
        $targetCsl = Join-Path $DistCslDir $cslName
        if (Test-Path $targetCsl) {
            Remove-Item -Path $targetCsl -Force
            Write-Host "CSL aus Build entfernt: $cslName" -ForegroundColor Yellow
        }
    }
}

# Prüfen, ob die kompilierte Exe vorhanden ist
$DistDir = Join-Path $ProjectRoot "build_nuitka\main.dist"
$ExePath = Join-Path $DistDir "SchreibmaschinePY.exe"
if (-not (Test-Path $ExePath)) {
    Write-Error "Kompilierte Exe nicht gefunden: $ExePath"
    exit 1
}

# Zielordner für Installer & ZIP sicherstellen
$OutDir = Join-Path $ProjectRoot "dist_installer"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

# 3. Inno Setup suchen und Installer bauen
if (-not $SkipInstaller) {
    Write-Host "[3/4] Suche Inno Setup (ISCC.exe)..." -ForegroundColor Cyan
    $Iscc = Get-Item @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    ) -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName

    if (-not $Iscc) {
        Write-Error "ISCC.exe (Inno Setup 6) wurde nicht gefunden. Bitte zuerst installieren."
        exit 1
    }

    if (-not (Test-Path "installer.iss")) {
        Write-Error "installer.iss nicht im Projektordner gefunden."
        exit 1
    }

    Write-Host "Kompiliere Installer (v$AppVersion) mit: $Iscc" -ForegroundColor Cyan
    & $Iscc "/DAppVersion=$AppVersion" "installer.iss"

    if ($LASTEXITCODE -ne 0) {
        Write-Error "Inno Setup fehlgeschlagen (Exitcode $LASTEXITCODE)."
        exit $LASTEXITCODE
    }
    Write-Host "Installer erstellt: dist_installer\SchreibmaschinePY_Setup.exe" -ForegroundColor Green
} else {
    Write-Host "[3/4] Inno Setup übersprungen (-SkipInstaller)." -ForegroundColor Yellow
}

# 4. Portable ZIP erstellen
if (-not $SkipZip) {
    Write-Host "[4/4] Erstelle portable ZIP-Version..." -ForegroundColor Cyan

    $StageRoot = Join-Path $ProjectRoot "build_nuitka\_portable_stage"
    $StageApp  = Join-Path $StageRoot "SchreibmaschinePY"
    $ZipPath   = Join-Path $OutDir "SchreibmaschinePY_Portable.zip"

    Remove-Item -Recurse -Force $StageRoot -ErrorAction SilentlyContinue
    Remove-Item -Force $ZipPath -ErrorAction SilentlyContinue

    New-Item -ItemType Directory -Force -Path $StageApp | Out-Null
    Copy-Item -Path "$DistDir\*" -Destination $StageApp -Recurse -Force

    foreach ($extraFile in @("Zusatzprogramme_installieren.cmd", "README_INSTALL.txt", "LICENSE.txt", "THIRD_PARTY_LICENSES.txt")) {
        if (Test-Path $extraFile) {
            Copy-Item -Path $extraFile -Destination $StageApp -Force
        }
    }

    New-Item -ItemType File -Path (Join-Path $StageApp "portable.flag") -Force | Out-Null

    Compress-Archive -Path $StageApp -DestinationPath $ZipPath -CompressionLevel Optimal -Force
    Remove-Item -Recurse -Force $StageRoot -ErrorAction SilentlyContinue

    Write-Host "Portable ZIP erstellt: dist_installer\SchreibmaschinePY_Portable.zip" -ForegroundColor Green
} else {
    Write-Host "[4/4] Portable ZIP übersprungen (-SkipZip)." -ForegroundColor Yellow
}

Write-Host "`n=== Build-Pipeline abgeschlossen! ===" -ForegroundColor Green
Get-ChildItem -Path $OutDir -File | Select-Object Name, @{Name="MB";Expression={[math]::Round($_.Length / 1MB, 1)}} | Format-Table -AutoSize