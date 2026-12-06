from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
import yaml

import main as app_main
from core.project import (
    DJPR_FORMAT,
    DJPR_SCHEMA_VERSION,
    BookProject,
    ProjectArchiveError,
    export_project_zip,
    import_project_zip,
)


def test_create_project_writes_djpr_and_loads_via_djpr(tmp_path: Path) -> None:
    proj_dir = tmp_path / "MeinRoman"
    created = BookProject.create(proj_dir, title="Mein Roman", author="Sven")

    djpr = created.djpr_path
    assert djpr.is_file()
    assert djpr.suffix == ".djpr"

    manifest = yaml.safe_load(djpr.read_text(encoding="utf-8"))
    assert manifest["format"] == DJPR_FORMAT
    assert manifest["schema_version"] == DJPR_SCHEMA_VERSION
    assert manifest["manifest"] == "projekt.yaml"
    assert manifest["title"] == "Mein Roman"

    reloaded = BookProject.load(djpr)
    assert reloaded.root == proj_dir.resolve()
    assert reloaded.title == "Mein Roman"
    assert reloaded.author == "Sven"
    assert "01_kapitel_eins.dj" in reloaded.chapters


def test_load_legacy_project_without_djpr_still_works(tmp_path: Path) -> None:
    proj_dir = tmp_path / "AltProjekt"
    created = BookProject.create(proj_dir, title="Altbestand")
    created.djpr_path.unlink()
    assert not list(proj_dir.glob("*.djpr"))

    loaded = BookProject.load(proj_dir)
    assert loaded.title == "Altbestand"
    assert loaded.chapters == ["01_kapitel_eins.dj"]


def test_djpr_rejects_path_traversal_in_manifest(tmp_path: Path) -> None:
    proj_dir = tmp_path / "Evil"
    proj_dir.mkdir()
    bad_djpr = proj_dir / "bad.djpr"
    bad_djpr.write_text("manifest: ../outside.yaml\n", encoding="utf-8")

    with pytest.raises(ValueError, match="außerhalb des Projektordners"):
        BookProject.load(bad_djpr)


def test_startup_target_detection(tmp_path: Path) -> None:
    proj_dir = tmp_path / "StartBuch"
    proj = BookProject.create(proj_dir, title="Startbuch")
    dj_file = proj.manuscript_dir / "01_kapitel_eins.dj"

    assert app_main._extract_startup_target(["--flag", str(proj.djpr_path)]) == proj.djpr_path.resolve()
    assert app_main._extract_startup_target([str(dj_file)]) == dj_file.resolve()
    assert app_main._extract_startup_target([str(proj_dir)]) == proj_dir.resolve()


def test_export_and_import_project_zip_excludes_snapshots_and_temp(tmp_path: Path) -> None:
    proj_dir = tmp_path / "BuchExport"
    proj = BookProject.create(proj_dir, title="Reisebuch")

    # Zusätzliche relevante Projektdateien + auszuschließende Dateien anlegen
    (proj_dir / "bilder").mkdir()
    (proj_dir / "bilder" / "karte.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (proj_dir / "literatur.bib").write_text("@book{test2026, title={Test}}\n", encoding="utf-8")
    (proj_dir / "lexikon.yaml").write_text("eintraege: []\n", encoding="utf-8")
    proj.create_snapshot(proj.manuscript_dir / "01_kapitel_eins.dj")
    (proj_dir / "entwurf.tmp").write_text("temp", encoding="utf-8")
    (proj_dir / "__pycache__").mkdir()
    (proj_dir / "__pycache__" / "junk.pyc").write_bytes(b"pyc")

    # Export direkt in den Projektordner testen (darf sich nicht selbst einpacken!)
    zip_file = export_project_zip(proj, proj_dir / "Reisebuch.zip")
    assert zip_file.is_file()

    with zipfile.ZipFile(zip_file, "r") as zf:
        names = set(zf.namelist())

    assert "projekt.yaml" in names
    assert "Reisebuch.djpr" in names
    assert "manuskript/01_kapitel_eins.dj" in names
    assert "bilder/karte.png" in names
    assert "literatur.bib" in names
    assert "lexikon.yaml" in names
    assert not any(n.startswith(".snapshots/") for n in names)
    assert not any(n.startswith("__pycache__/") for n in names)
    assert "entwurf.tmp" not in names
    assert "Reisebuch.zip" not in names

    # In leeren Ordner importieren und wieder laden
    import_dest = tmp_path / "Importiert"
    imported_root = import_project_zip(zip_file, import_dest)
    assert imported_root == import_dest.resolve()
    reloaded = BookProject.load(imported_root)
    assert reloaded.title == "Reisebuch"
    assert (imported_root / "bilder" / "karte.png").is_file()

    # Zweiter Import in denselben Ordner muss Konflikt melden (kein stilles Überschreiben)
    with pytest.raises(ProjectArchiveError, match="bereits vorhandene Dateien"):
        import_project_zip(zip_file, import_dest)


@pytest.mark.parametrize(
    "bad_member",
    [
        "../ausbruch.txt",
        "manuskript/../../ausbruch.txt",
        "/absolut/evil.txt",
        "C:/Windows/evil.txt",
    ],
)
def test_import_project_zip_blocks_zip_slip(tmp_path: Path, bad_member: str) -> None:
    malicious = tmp_path / "evil.zip"
    with zipfile.ZipFile(malicious, "w") as zf:
        zf.writestr("projekt.yaml", "titel: Test\n")
        zf.writestr(bad_member, "payload")

    dest = tmp_path / "safe_dest"
    with pytest.raises(ProjectArchiveError):
        import_project_zip(malicious, dest)
    assert not dest.exists()


def test_import_project_zip_blocks_symlinks_and_non_project_zips(tmp_path: Path) -> None:
    sym_zip = tmp_path / "symlink.zip"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        zf.writestr("projekt.yaml", "titel: Test\n")
        info = zipfile.ZipInfo("link.dj")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")

    with pytest.raises(ProjectArchiveError, match="Symlinks"):
        import_project_zip(sym_zip, tmp_path / "out_sym")

    other_zip = tmp_path / "random.zip"
    with zipfile.ZipFile(other_zip, "w") as zf:
        zf.writestr("hallo.txt", "kein projekt")

    with pytest.raises(ProjectArchiveError, match="projekt.yaml"):
        import_project_zip(other_zip, tmp_path / "out_other")
