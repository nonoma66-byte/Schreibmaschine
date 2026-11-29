from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.themes import get_app_root, get_user_themes_dir, resolve_theme_asset, save_user_theme

PLUGIN_META = {
    "name": "Chassis-Auswahl & Tester",
    "version": "1.1",
    "description": "Testet und wechselt Typenwerk-Chassis-Bilder live im laufenden Editor.",
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


class ChassisPickerDialog(QDialog):
    """Nicht-modaler Live-Tester für Typenwerk-Chassis-Bilder."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._last_dir = str(get_app_root() / "assets")

        self.setWindowTitle("Chassis-Bilder testen & auswählen")
        self.resize(440, 500)
        self._build_ui()
        self._reload_list()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        info = QLabel(
            "Klicke ein Bild an, um es sofort live im Editor zu sehen.\n"
            "Eigene Bilder einfach in assets/chassis/ ablegen oder unten wählen."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_item_selected)
        layout.addWidget(self.list_widget, stretch=1)

        self.preview_lbl = QLabel("Vorschau")
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setFixedHeight(130)
        self.preview_lbl.setStyleSheet("border: 1px solid rgba(128,128,128,0.4); border-radius: 4px;")
        layout.addWidget(self.preview_lbl)

        row_browse = QHBoxLayout()
        btn_browse = QPushButton("Bild von Festplatte testen…")
        btn_browse.clicked.connect(self._browse_image)
        btn_refresh = QPushButton("Liste aktualisieren")
        btn_refresh.clicked.connect(self._reload_list)
        row_browse.addWidget(btn_browse, stretch=1)
        row_browse.addWidget(btn_refresh)
        layout.addLayout(row_browse)

        row_bottom = QHBoxLayout()
        btn_save = QPushButton("Für aktuelles Theme speichern")
        btn_save.setToolTip("Speichert das aktuelle Theme mit diesem Chassis als Benutzer-Theme (.json)")
        btn_save.clicked.connect(self._save_to_theme)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)
        row_bottom.addWidget(btn_save, stretch=1)
        row_bottom.addWidget(btn_close)
        layout.addLayout(row_bottom)

    def _collect_images(self) -> list[tuple[str, str]]:
        """Liefert [(Anzeigename, chassis_image_wert), ...]."""
        entries: list[tuple[str, str]] = [
            ("— Standard (assets/typenwerk.*) —", ""),
            ("— Kein Foto-Chassis (nur Vektor-Korb) —", "none"),
        ]
        seen: set[str] = set()

        search_dirs = [
            ("assets/chassis", get_app_root() / "assets" / "chassis"),
            ("Benutzer-Themes", get_user_themes_dir() / "chassis"),
            ("Benutzer-Assets", get_user_themes_dir() / "assets"),
        ]
        for label_prefix, folder in search_dirs:
            if not folder.exists():
                continue
            for f in sorted(folder.iterdir()):
                if f.is_file() and f.suffix.lower() in IMAGE_EXTS:
                    key = str(f.resolve()).lower()
                    if key not in seen:
                        seen.add(key)
                        entries.append((f"{f.name}  ({label_prefix})", f.name))

        # Standard-typenwerk.* aus assets/ zusätzlich explizit zeigen
        assets_dir = get_app_root() / "assets"
        if assets_dir.exists():
            for f in sorted(assets_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in IMAGE_EXTS and "typenwerk" in f.stem.lower():
                    key = str(f.resolve()).lower()
                    if key not in seen:
                        seen.add(key)
                        entries.append((f"{f.name}  (assets)", f.name))

        return entries

    def _reload_list(self) -> None:
        current_val = str(getattr(self.ctx.editor.theme, "chassis_image", "") or "")
        self.list_widget.blockSignals(True)
        self.list_widget.clear()

        selected_row = 0
        for idx, (label, val) in enumerate(self._collect_images()):
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, val)
            self.list_widget.addItem(item)
            if val == current_val:
                selected_row = idx

        self.list_widget.setCurrentRow(selected_row)
        self.list_widget.blockSignals(False)
        self._update_preview(current_val)

    def _apply_chassis(self, value: str) -> None:
        theme = self.ctx.editor.theme
        theme.chassis_image = value
        self.ctx.editor.overlay.reload_theme_assets(theme)
        self._update_preview(value)

    def _update_preview(self, value: str) -> None:
        if value.lower() in ("none", "off", "aus"):
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText("Kein Foto-Chassis aktiv")
            return

        path = None
        if value:
            path = resolve_theme_asset(value, subdirs=("", "chassis", "images"))
        else:
            for name in ("typenwerk.png", "typenwerk.jpg", "typenwerk.jpeg"):
                cand = get_app_root() / "assets" / name
                if cand.is_file():
                    path = cand
                    break

        if path is None:
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText("Keine Bilddatei gefunden")
            return

        pm = QPixmap(str(path))
        if pm.isNull():
            self.preview_lbl.setPixmap(QPixmap())
            self.preview_lbl.setText("Bild konnte nicht geladen werden")
            return

        scaled = pm.scaled(
            390,
            118,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_lbl.setPixmap(scaled)

    def _on_item_selected(self, current: QListWidgetItem | None, _previous) -> None:
        if current is None:
            return
        val = str(current.data(Qt.ItemDataRole.UserRole) or "")
        self._apply_chassis(val)

    def _browse_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Chassis-Bild zum Testen wählen",
            self._last_dir,
            "Bilder (*.png *.jpg *.jpeg *.webp);;Alle Dateien (*.*)",
        )
        if not file_path:
            return
        src = Path(file_path)
        self._last_dir = str(src.parent)

        # In Liste anhängen & sofort live anwenden
        item = QListWidgetItem(f"{src.name}  (Extern)")
        item.setData(Qt.ItemDataRole.UserRole, str(src))
        self.list_widget.addItem(item)
        self.list_widget.setCurrentItem(item)

    def _save_to_theme(self) -> None:
        theme = self.ctx.editor.theme
        val = str(getattr(theme, "chassis_image", "") or "").strip()

        # Externe Datei bei Bedarf sauber in den Benutzer-Chassis-Ordner kopieren
        if val and Path(val).is_absolute() and Path(val).is_file():
            src = Path(val)
            target_dir = get_user_themes_dir() / "chassis"
            target_dir.mkdir(parents=True, exist_ok=True)
            dst = target_dir / src.name
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            theme.chassis_image = f"chassis/{dst.name}"

        saved_path = save_user_theme(theme)
        if hasattr(self.ctx.window, "refresh_themes"):
            self.ctx.window.refresh_themes()
        self.ctx.show_status(f"Chassis in Theme „{theme.name}“ gespeichert ({saved_path.name}).")
        QMessageBox.information(
            self,
            "Gespeichert",
            f"Das Chassis wurde für das Theme „{theme.name}“ gespeichert:\n{saved_path}",
        )


BTN_OBJ_NAME = "pluginChassisPickerBtn"


def register(ctx) -> None:
    active_dlg: list[ChassisPickerDialog | None] = [None]
    panel_btn: QPushButton | None = None

    def open_picker() -> None:
        if active_dlg[0] is None:
            active_dlg[0] = ChassisPickerDialog(ctx, parent=ctx.window)
        dlg = active_dlg[0]
        dlg._reload_list()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    # Button im Ansicht-Panel direkt unter dem Typenrad-Button (bzw. Theme-Dropdown) einhängen
    vp = getattr(ctx.window, "view_panel", None)
    theme_combo = getattr(vp, "theme_combo", None) if vp is not None else None
    parent_layout = theme_combo.parentWidget().layout() if theme_combo is not None else None

    if parent_layout is not None and theme_combo is not None:
        old_btn = vp.findChild(QPushButton, BTN_OBJ_NAME)
        if old_btn is not None:
            old_btn.setParent(None)
            old_btn.deleteLater()

        panel_btn = QPushButton("Chassis-Bilder testen…")
        panel_btn.setObjectName(BTN_OBJ_NAME)
        panel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        panel_btn.setToolTip("Typenwerk-Chassis-Bilder live im Editor testen und wechseln")
        panel_btn.clicked.connect(open_picker)

        anchor = vp.findChild(QPushButton, "pluginDaisyWheelBtn") or theme_combo
        idx = parent_layout.indexOf(anchor)
        if idx >= 0:
            parent_layout.insertWidget(idx + 1, panel_btn)
        else:
            parent_layout.addWidget(panel_btn)

    def cleanup() -> None:
        nonlocal panel_btn
        if panel_btn is not None:
            panel_btn.setParent(None)
            panel_btn.deleteLater()
            panel_btn = None
        if active_dlg[0] is not None:
            active_dlg[0].close()
            active_dlg[0].deleteLater()
            active_dlg[0] = None

    ctx.on_unload(cleanup)
    ctx.add_command(
        title="Chassis-Bilder testen & wechseln…",
        callback=open_picker,
        keywords="chassis typenwerk bild grafik theme vorschau",
    )