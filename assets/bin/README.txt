# Externe MIT-CLI-Binaries für die JSON-Import-Pipeline (Spec 005, Phase 4)

Hier (oder im Benutzerverzeichnis `%APPDATA%\SchreibmaschinePY\bin\`) können
die optionalen, eigenständigen MIT-Parser-Binaries abgelegt werden:

* `taxolang.exe` (oder `taxo.exe`): TaxoLang-CLI (`parse <DATEI> --format json`)
* `cook2json.exe`: Cooklang-CLI auf Basis von `cooklang-rs` + `serde_json`

Fehlt ein Binary, bleibt SchreibmaschinePY vollständig funktionsfähig – der
Fach-Import-Dialog weist dann direkt auf das fehlende Binary hin.
