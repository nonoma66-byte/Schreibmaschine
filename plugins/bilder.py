from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

PLUGIN_META = {
    "name": "Bilder einfügen",
    "version": "1.1",
    "description": "Fügt Bilder mit Vorschau, Ausrichtung, automatischer Kopie in bilder/ und Djot-Attributen ein.",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".tif", ".tiff"}
FILE_FILTER = "Bilder (*.png *.jpg *.jpeg *.webp *.gif *.svg *.bmp *.tif *.tiff);;Alle Dateien (*.*)"

ALIGN_OPTIONS: list[tuple[str, str]] = [
    ("Zentriert", ".zentriert"),
    ("Linksbündig", ".links"),
    ("Rechtsbündig", ".rechts"),
    ("Standard (ohne Klasse)", ""),
]


def _slugify_filename(name: str) -> str:
    """Bereinigt Dateinamen für problemlose Djot-/Pandoc-/Typst-Pfade."""
    stem = Path(name).stem
    suffix = Path(name).suffix.lower()
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
    }
    for src, dst in replacements.items():
        stem = stem.replace(src, dst)
    normalized = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", normalized).strip("_").lower()
    return f"{cleaned or 'bild'}{suffix}"


def _format_file_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _resolve_base_dir(ctx) -> tuple[Path | None, str]:
    """Ermittelt das Projektverzeichnis (oder den Ordner der aktuellen Datei)."""
    proj = ctx.project
    if proj is not None:
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if root is not None:
            return Path(root), "Projektordner"

    doc = ctx.current_doc
    if doc is not None and getattr(doc, "path", None):
        return Path(doc.path).parent, "Dokumentordner"

    return None, ""


class ImageInsertDialog(QDialog):
    """Komfortabler Dialog zum Auswählen, Ausrichten, Kopieren und Einfügen von Bildern in Djot."""

    def __init__(self, ctx, initial_alt: str = "", parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.config = ctx.load_config(
            {
                "default_width": "80%",
                "default_align": ".zentriert",
                "copy_to_project": True,
                "last_dir": "",
            }
        )
        self.base_dir, self.base_label = _resolve_base_dir(ctx)
        self.images_dir: Path | None = (self.base_dir / "bilder") if self.base_dir else None
        self.selected_source: Path | None = None
        self.result_djot: str = ""

        self.setWindowTitle("Bild einfügen (Djot)")
        self.resize(620, 590)
        self._build_ui(initial_alt)
        self._populate_project_images()
        self._update_preview_djot()

    def _build_ui(self, initial_alt: str) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(10)

        # --- 1. Quelle wählen ---
        src_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Bilddatei auswählen oder Pfad eingeben…")
        self.path_edit.textChanged.connect(self._on_path_text_changed)

        btn_browse = QPushButton("Durchsuchen…")
        btn_browse.clicked.connect(self._browse_file)
        src_row.addWidget(self.path_edit, 1)
        src_row.addWidget(btn_browse)
        root_layout.addLayout(src_row)

        # Bereits vorhandene Bilder im Projektordner bilder/
        existing_row = QHBoxLayout()
        existing_row.addWidget(QLabel("Vorhandene Bilder (bilder/):"))
        self.existing_combo = QComboBox()
        self.existing_combo.currentIndexChanged.connect(self._on_existing_selected)
        existing_row.addWidget(self.existing_combo, 1)
        root_layout.addLayout(existing_row)

        # --- 2. Bildvorschau ---
        self.preview_label = QLabel("Noch kein Bild ausgewählt")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(180)
        self.preview_label.setMaximumHeight(220)
        self.preview_label.setStyleSheet(
            "QLabel { background: #ECE8DE; border: 1px solid #C8C1B4; border-radius: 4px; color: #6E6A62; }"
        )
        root_layout.addWidget(self.preview_label)

        self.info_label = QLabel("")
        self.info_label.setStyleSheet("color: #666; font-size: 11px;")
        root_layout.addWidget(self.info_label)

        # --- 3. Optionen ---
        form = QFormLayout()
        form.setSpacing(8)

        self.alt_edit = QLineEdit(initial_alt.strip())
        self.alt_edit.setPlaceholderText("z. B. Historische Karte von Dessau (1878) [@quelle]")
        self.alt_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("Bildunterschrift / Alt-Text:", self.alt_edit)

        size_align_row = QHBoxLayout()
        self.width_combo = QComboBox()
        self.width_combo.setEditable(True)
        self.width_combo.addItems(["Originalgröße", "100%", "80%", "70%", "60%", "50%", "40%", "10cm", "12cm"])
        saved_width = str(self.config.get("default_width", "80%"))
        idx = self.width_combo.findText(saved_width)
        if idx >= 0:
            self.width_combo.setCurrentIndex(idx)
        else:
            self.width_combo.setCurrentText(saved_width)
        self.width_combo.currentTextChanged.connect(self._update_preview_djot)

        self.align_combo = QComboBox()
        for label, cls_name in ALIGN_OPTIONS:
            self.align_combo.addItem(label, userData=cls_name)
        saved_align = str(self.config.get("default_align", ".zentriert"))
        a_idx = self.align_combo.findData(saved_align)
        self.align_combo.setCurrentIndex(a_idx if a_idx >= 0 else 0)
        self.align_combo.currentIndexChanged.connect(self._update_preview_djot)

        size_align_row.addWidget(self.width_combo, 1)
        size_align_row.addWidget(QLabel("  Ausrichtung:"))
        size_align_row.addWidget(self.align_combo, 1)
        form.addRow("Breite:", size_align_row)

        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("optional, z. B. fig-karte oder .rahmen")
        self.id_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("ID / Zusatzklasse:", self.id_edit)

        self.copy_check = QCheckBox(
            f"Bild automatisch in {self.base_label}/bilder/ kopieren"
            if self.base_dir
            else "Bild in bilder/ kopieren (erst nach Speichern/Projektöffnen verfügbar)"
        )
        self.copy_check.setChecked(bool(self.config.get("copy_to_project", True)) and self.base_dir is not None)
        self.copy_check.setEnabled(self.base_dir is not None)
        self.copy_check.toggled.connect(self._update_preview_djot)
        form.addRow("", self.copy_check)

        root_layout.addLayout(form)

        # --- 4. Live-Vorschau des Djot-Codes ---
        root_layout.addWidget(QLabel("Djot-Vorschau:"))
        self.djot_preview = QTextEdit()
        self.djot_preview.setReadOnly(True)
        self.djot_preview.setFixedHeight(64)
        self.djot_preview.setStyleSheet("font-family: 'Courier New', monospace; font-size: 12px;")
        root_layout.addWidget(self.djot_preview)

        # --- 5. Buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("Einfügen")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root_layout.addWidget(buttons)

    def _populate_project_images(self) -> None:
        self.existing_combo.blockSignals(True)
        self.existing_combo.clear()
        self.existing_combo.addItem("— neues Bild von Festplatte wählen —", None)

        if self.images_dir and self.images_dir.exists():
            files = [
                p for p in sorted(self.images_dir.iterdir())
                if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
            ]
            for img in files:
                self.existing_combo.addItem(img.name, str(img))
        self.existing_combo.blockSignals(False)

    def _browse_file(self) -> None:
        start_dir = self.config.get("last_dir") or (
            str(self.images_dir) if self.images_dir and self.images_dir.exists() else str(Path.home())
        )
        file_path, _ = QFileDialog.getOpenFileName(self, "Bild auswählen", start_dir, FILE_FILTER)
        if not file_path:
            return
        self.config["last_dir"] = str(Path(file_path).parent)
        self.existing_combo.blockSignals(True)
        self.existing_combo.setCurrentIndex(0)
        self.existing_combo.blockSignals(False)
        self.path_edit.setText(file_path)

    def _on_existing_selected(self, index: int) -> None:
        data = self.existing_combo.itemData(index)
        if data:
            self.path_edit.setText(str(data))

    def _on_path_text_changed(self, text: str) -> None:
        raw = text.strip()
        p = Path(raw) if raw else None
        if p and p.is_file():
            self.selected_source = p
            self._update_image_preview(p)
            if not self.alt_edit.text().strip():
                self.alt_edit.setText(p.stem.replace("_", " ").replace("-", " ").strip())
        else:
            self.selected_source = None
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText("Vorschau nicht verfügbar")
            self.info_label.setText("")
        self._update_preview_djot()

    def _update_image_preview(self, path: Path) -> None:
        pix = QPixmap(str(path))
        if pix.isNull():
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText(f"Keine Vorschau für {path.suffix.upper()} verfügbar")
            self.info_label.setText(f"{path.name} · {_format_file_size(path.stat().st_size)}")
            return

        scaled = pix.scaled(
            540,
            200,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_label.setPixmap(scaled)
        self.info_label.setText(
            f"{path.name} · {pix.width()} × {pix.height()} px · {_format_file_size(path.stat().st_size)}"
        )

    def _target_relative_path(self) -> str:
        raw = self.path_edit.text().strip()
        if not raw:
            return "bilder/beispiel.png"

        src = Path(raw)
        if self.images_dir and src.is_file():
            try:
                rel_to_base = src.resolve().relative_to(self.base_dir.resolve())
                return rel_to_base.as_posix()
            except ValueError:
                pass

            if self.copy_check.isChecked():
                return f"bilder/{_slugify_filename(src.name)}"

        return src.as_posix()

    def _build_djot_snippet(self, img_path: str) -> str:
        alt = self.alt_edit.text().strip()
        width = self.width_combo.currentText().strip()
        align_cls = str(self.align_combo.currentData() or "").strip()
        extra_raw = self.id_edit.text().strip()

        attrs: list[str] = []
        if align_cls:
            attrs.append(align_cls)
        if extra_raw:
            for token in extra_raw.split():
                if token in (".zentriert", ".links", ".rechts"):
                    if token not in attrs:
                        attrs.append(token)
                elif token.startswith(("#", ".")):
                    attrs.append(token)
                else:
                    attrs.append(f"#{token}")
        if width and width.lower() != "originalgröße":
            attrs.append(f"width={width}")

        attr_str = f"{{{ ' '.join(attrs) }}}" if attrs else ""
        return f"![{alt}]({img_path}){attr_str}"

    def _update_preview_djot(self) -> None:
        snippet = self._build_djot_snippet(self._target_relative_path())
        self.djot_preview.setPlainText(snippet)

    def _copy_image_if_needed(self, src: Path) -> str:
        if not self.base_dir or not self.images_dir:
            return src.as_posix()

        try:
            rel = src.resolve().relative_to(self.base_dir.resolve())
            return rel.as_posix()
        except ValueError:
            pass

        if not self.copy_check.isChecked():
            return src.as_posix()

        self.images_dir.mkdir(parents=True, exist_ok=True)
        clean_name = _slugify_filename(src.name)
        target = self.images_dir / clean_name

        counter = 1
        while target.exists():
            if target.stat().st_size == src.stat().st_size:
                break
            target = self.images_dir / f"{Path(clean_name).stem}_{counter}{Path(clean_name).suffix}"
            counter += 1

        if not target.exists():
            shutil.copy2(src, target)

        return f"bilder/{target.name}"

    def _on_accept(self) -> None:
        raw = self.path_edit.text().strip()
        if not raw:
            QMessageBox.warning(self, "Kein Bild gewählt", "Bitte wähle zuerst eine Bilddatei aus.")
            return

        src = Path(raw)
        try:
            if src.is_file():
                final_path = self._copy_image_if_needed(src)
            else:
                final_path = raw.replace("\\", "/")
        except OSError as exc:
            QMessageBox.critical(self, "Kopierfehler", f"Das Bild konnte nicht kopiert werden:\n{exc}")
            return

        self.config["default_width"] = self.width_combo.currentText().strip() or "80%"
        self.config["default_align"] = str(self.align_combo.currentData() or "")
        self.config["copy_to_project"] = self.copy_check.isChecked()
        self.ctx.save_config(self.config)

        self.result_djot = self._build_djot_snippet(final_path)
        self.accept()


def register(ctx):
    """Einstiegspunkt des Bild-Plugins."""

    def open_image_dialog():
        selected_text = ctx.get_selection().strip()
        dlg = ImageInsertDialog(ctx, initial_alt=selected_text, parent=ctx.window)
        if dlg.exec() and dlg.result_djot:
            snippet = f"\n{dlg.result_djot}\n"
            if selected_text:
                ctx.replace_selection(snippet)
            else:
                ctx.insert_text(snippet)
            ctx.show_status("Bild in Djot eingefügt.", 3000)

    ctx.add_command(
        title="Bild einfügen…",
        callback=open_image_dialog,
        shortcut="Ctrl+Alt+B",
        keywords="bild grafik foto abbildung image figure",
    )

    def on_context_menu(menu, editor):
        act = QAction("Bild einfügen…", menu)
        act.triggered.connect(open_image_dialog)
        menu.addAction(act)

    ctx.add_context_menu_hook(on_context_menu)