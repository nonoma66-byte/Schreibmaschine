"""
Theme-konformer Ressourcen-Downloader-Dialog (Spec 012 / Issue #1).

Erlaubt das optionale Ein-Klick-Nachladen fremdlizenzierter Zusatz-Ressourcen
(Hunspell-Wörterbücher, OpenThesaurus, CSL-Zitierstile, ECI-ICC-Farbprofile)
inkl. SHA-256-Integritätsprüfung, editierbarer URLs & Fortschrittsanzeige.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.downloader import (
    RESOURCE_CATALOG,
    RESOURCE_CATEGORIES,
    DownloadCancelled,
    DownloadError,
    DownloadResult,
    ResourceSpec,
    download_custom_csl,
    download_resource,
    get_resource_target_dir,
    is_resource_installed,
    resolve_part_url_and_sha256,
)
from core.settings import AppSettings, get_user_data_dir


class _DownloadWorker(QThread):
    progressChanged = Signal(int, int, str)
    finishedResult = Signal(object, str)  # (DownloadResult | None, error_text)

    def __init__(
        self,
        *,
        spec: ResourceSpec | None = None,
        custom_csl_url: str = "",
        custom_csl_sha256: str = "",
        custom_urls: dict[str, str] | None = None,
        custom_hashes: dict[str, str] | None = None,
        user_data_dir: Path | None = None,
    ):
        super().__init__()
        self._spec = spec
        self._custom_csl_url = custom_csl_url
        self._custom_csl_sha256 = custom_csl_sha256
        self._custom_urls = dict(custom_urls or {})
        self._custom_hashes = dict(custom_hashes or {})
        self._user_data_dir = user_data_dir
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _is_cancelled(self) -> bool:
        return self._cancelled

    def run(self) -> None:
        try:
            if self._spec is not None:
                res = download_resource(
                    self._spec,
                    user_data_dir=self._user_data_dir,
                    custom_urls=self._custom_urls,
                    custom_hashes=self._custom_hashes,
                    progress_cb=lambda rec, tot, msg: self.progressChanged.emit(rec, tot, msg),
                    cancel_check=self._is_cancelled,
                )
            else:
                res = download_custom_csl(
                    self._custom_csl_url,
                    expected_sha256=self._custom_csl_sha256,
                    user_data_dir=self._user_data_dir,
                    progress_cb=lambda rec, tot, msg: self.progressChanged.emit(rec, tot, msg),
                    cancel_check=self._is_cancelled,
                )
            self.finishedResult.emit(res, "")
        except DownloadCancelled as exc:
            self.finishedResult.emit(None, str(exc))
        except DownloadError as exc:
            self.finishedResult.emit(None, str(exc))
        except Exception as exc:
            self.finishedResult.emit(None, f"Unerwarteter Fehler: {exc}")


class ResourceDownloaderDialog(QDialog):
    """Zentraler 4-Reiter-Dialog zum Nachladen optionaler Ressourcen (mit SHA-256-Prüfung)."""

    def __init__(
        self,
        settings: AppSettings | None = None,
        *,
        initial_category: str = "dicts",
        theme: Any = None,
        user_data_dir: Path | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.settings = settings if settings is not None else AppSettings.load()
        self._user_data_dir = user_data_dir
        self._worker: _DownloadWorker | None = None
        self.downloaded_files: list[Path] = []
        self.downloaded_categories: set[str] = set()

        self._url_edits: dict[str, QLineEdit] = {}
        self._hash_edits: dict[str, QLineEdit] = {}
        self._status_labels: dict[str, QLabel] = {}
        self._dl_buttons: dict[str, QPushButton] = {}
        self._active_category: str = initial_category

        self.setWindowTitle("Zusatz-Ressourcen herunterladen (SHA-256-geprüft)")
        self.resize(780, 620)
        self.setMinimumSize(640, 480)

        self._build_ui(initial_category)
        if theme is not None:
            self.apply_theme(theme)

    def _build_ui(self, initial_category: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        intro = QLabel(
            "Hier kannst du lizenzgetrennte Zusatzdateien direkt in deinen Benutzerordner "
            f"({self._display_target_root()}) nachladen. Alle gepinnten Standard-Quellen werden "
            "vor dem Speichern per SHA-256-Prüfsumme verifiziert; URLs lassen sich bei Bedarf "
            "(z. B. für Intranet-Spiegel oder Link-Wechsel) jederzeit anpassen."
        )
        intro.setWordWrap(True)
        intro.setObjectName("resIntro")
        root.addWidget(intro)

        self.tabs = QTabWidget()
        cat_indices: dict[str, int] = {}
        for idx, (cat_key, cat_title) in enumerate(RESOURCE_CATEGORIES):
            tab = self._build_category_tab(cat_key)
            self.tabs.addTab(tab, cat_title)
            cat_indices[cat_key] = idx
        if initial_category in cat_indices:
            self.tabs.setCurrentIndex(cat_indices[initial_category])
        root.addWidget(self.tabs, stretch=1)

        # Fortschritts- & Statusbereich
        prog_frame = QFrame()
        prog_v = QVBoxLayout(prog_frame)
        prog_v.setContentsMargins(0, 2, 0, 2)
        prog_v.setSpacing(4)

        self.status_lbl = QLabel("Bereit.")
        self.status_lbl.setWordWrap(True)
        prog_v.addWidget(self.status_lbl)

        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.btn_cancel_dl = QPushButton("Abbrechen")
        self.btn_cancel_dl.hide()
        self.btn_cancel_dl.clicked.connect(self._cancel_active_download)
        prog_row.addWidget(self.progress_bar, stretch=1)
        prog_row.addWidget(self.btn_cancel_dl)
        prog_v.addLayout(prog_row)
        root.addWidget(prog_frame)

        # Untere Aktionsleiste
        bottom = QHBoxLayout()
        btn_open_dir = QPushButton("Zielordner öffnen")
        btn_open_dir.clicked.connect(self._open_current_category_dir)
        btn_reset_urls = QPushButton("Standard-URLs wiederherstellen")
        btn_reset_urls.clicked.connect(self._reset_all_urls)
        bottom.addWidget(btn_open_dir)
        bottom.addWidget(btn_reset_urls)
        bottom.addStretch()

        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    def _display_target_root(self) -> str:
        base = self._user_data_dir if self._user_data_dir is not None else get_user_data_dir()
        return str(base)

    def _build_category_tab(self, cat_key: str) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        vbox = QVBoxLayout(inner)
        vbox.setContentsMargins(6, 8, 8, 8)
        vbox.setSpacing(10)

        for spec in RESOURCE_CATALOG:
            if spec.category != cat_key:
                continue
            vbox.addWidget(self._build_resource_card(spec))

        # Im CSL-Reiter zusätzlich freie .csl-URL-Zeile anbieten
        if cat_key == "csl":
            vbox.addWidget(self._build_custom_csl_box())

        vbox.addStretch()
        scroll.setWidget(inner)
        return scroll

    def _build_resource_card(self, spec: ResourceSpec) -> QGroupBox:
        box = QGroupBox(spec.title)
        v = QVBoxLayout(box)
        v.setSpacing(6)

        top = QHBoxLayout()
        desc_lbl = QLabel(spec.description)
        desc_lbl.setWordWrap(True)
        status_lbl = QLabel("")
        status_lbl.setMinimumWidth(145)
        status_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._status_labels[spec.id] = status_lbl

        btn_dl = QPushButton("Herunterladen")
        btn_dl.setMinimumWidth(120)
        btn_dl.clicked.connect(lambda _c=False, s=spec: self._start_spec_download(s))
        self._dl_buttons[spec.id] = btn_dl

        top.addWidget(desc_lbl, stretch=1)
        top.addWidget(status_lbl)
        top.addWidget(btn_dl)
        v.addLayout(top)

        # Aufklappbare URL- & SHA-256-Zeilen
        meta_row = QHBoxLayout()
        has_default_sha = all(bool(p.default_sha256) for p in spec.parts)
        sha_badge = "🔒 SHA-256 gepinnt" if has_default_sha else "ℹ Inhaltsprüfung (Roll-Archiv)"
        lic_txt = f"{sha_badge}  ·  Lizenz: {spec.license_hint}" if spec.license_hint else sha_badge
        lic_lbl = QLabel(lic_txt)
        lic_lbl.setObjectName("resHint")
        btn_toggle_url = QPushButton("URL & SHA-256 anpassen ▸")
        btn_toggle_url.setCheckable(True)
        btn_toggle_url.setMaximumWidth(190)
        meta_row.addWidget(lic_lbl, stretch=1)
        meta_row.addWidget(btn_toggle_url)
        v.addLayout(meta_row)

        adv_widget = QWidget()
        adv_form = QFormLayout(adv_widget)
        adv_form.setContentsMargins(4, 4, 4, 2)
        adv_form.setSpacing(5)
        for part in spec.parts:
            eff_url, eff_sha = resolve_part_url_and_sha256(
                part, self.settings.resource_urls, self.settings.resource_sha256
            )
            u_edit = QLineEdit(eff_url)
            u_edit.setPlaceholderText(part.default_url)
            u_edit.editingFinished.connect(lambda k=part.url_key, p=part, e=u_edit: self._save_url_override(k, p, e))
            self._url_edits[part.url_key] = u_edit
            adv_form.addRow(f"URL ({part.target_filename}):", u_edit)

            h_edit = QLineEdit(eff_sha)
            h_edit.setPlaceholderText("Optional: erwartete SHA-256-Prüfsumme (64 Hex-Zeichen)")
            h_edit.editingFinished.connect(lambda k=part.url_key, p=part, e=h_edit: self._save_hash_override(k, p, e))
            self._hash_edits[part.url_key] = h_edit
            adv_form.addRow(f"SHA-256 ({part.target_filename}):", h_edit)

        adv_widget.setVisible(False)
        btn_toggle_url.toggled.connect(
            lambda checked, w=adv_widget, b=btn_toggle_url: (
                w.setVisible(checked),
                b.setText("URL & SHA-256 ausblenden ▾" if checked else "URL & SHA-256 anpassen ▸"),
            )
        )
        v.addWidget(adv_widget)

        self._refresh_card_status(spec)
        return box

    def _build_custom_csl_box(self) -> QGroupBox:
        box = QGroupBox("Beliebigen eigenen CSL-Zitierstil per URL laden")
        form = QFormLayout(box)
        form.setSpacing(6)

        url_row = QHBoxLayout()
        self.custom_csl_url_edit = QLineEdit()
        self.custom_csl_url_edit.setPlaceholderText("https://raw.githubusercontent.com/citation-style-language/styles/master/….csl")
        self.btn_custom_csl = QPushButton("Stil laden")
        self.btn_custom_csl.clicked.connect(self._start_custom_csl_download)
        url_row.addWidget(self.custom_csl_url_edit, stretch=1)
        url_row.addWidget(self.btn_custom_csl)
        form.addRow("CSL-Direkt-URL:", url_row)

        self.custom_csl_sha_edit = QLineEdit()
        self.custom_csl_sha_edit.setPlaceholderText("Optional: erwartete SHA-256-Prüfsumme (64 Hex-Zeichen)")
        form.addRow("SHA-256 (optional):", self.custom_csl_sha_edit)
        return box

    def _refresh_card_status(self, spec: ResourceSpec) -> None:
        installed = is_resource_installed(spec, user_data_dir=self._user_data_dir)
        lbl = self._status_labels.get(spec.id)
        btn = self._dl_buttons.get(spec.id)
        if lbl is not None:
            lbl.setText("✓ Installiert" if installed else "Noch nicht geladen")
        if btn is not None:
            btn.setText("Neu laden" if installed else "Herunterladen")

    def _save_url_override(self, url_key: str, part, edit: QLineEdit) -> None:
        val = edit.text().strip()
        if not val or val == part.default_url:
            self.settings.resource_urls.pop(url_key, None)
            edit.setText(part.default_url)
        else:
            self.settings.resource_urls[url_key] = val
            # Wenn URL von Standard abweicht und noch der alte Standard-Hash im Feld steht, Hash-Feld leeren
            h_edit = self._hash_edits.get(url_key)
            if h_edit is not None and h_edit.text().strip().lower() == part.default_sha256.lower():
                h_edit.setText("")
                self.settings.resource_sha256.pop(url_key, None)
        if self._user_data_dir is None:
            self.settings.save()

    def _save_hash_override(self, url_key: str, part, edit: QLineEdit) -> None:
        val = edit.text().strip().lower()
        if not val or val == part.default_sha256.lower():
            self.settings.resource_sha256.pop(url_key, None)
        else:
            self.settings.resource_sha256[url_key] = val
        if self._user_data_dir is None:
            self.settings.save()

    def _reset_all_urls(self) -> None:
        self.settings.resource_urls.clear()
        self.settings.resource_sha256.clear()
        for spec in RESOURCE_CATALOG:
            for part in spec.parts:
                if part.url_key in self._url_edits:
                    self._url_edits[part.url_key].setText(part.default_url)
                if part.url_key in self._hash_edits:
                    self._hash_edits[part.url_key].setText(part.default_sha256)
        if self._user_data_dir is None:
            self.settings.save()
        self.status_lbl.setText("Alle Standard-URLs und SHA-256-Prüfsummen wurden wiederhergestellt.")

    def _open_current_category_dir(self) -> None:
        idx = self.tabs.currentIndex()
        cat_key = RESOURCE_CATEGORIES[idx][0] if 0 <= idx < len(RESOURCE_CATEGORIES) else "dicts"
        subdir = "dicts" if cat_key in ("dicts", "openthesaurus") else cat_key
        folder = get_resource_target_dir(subdir, user_data_dir=self._user_data_dir)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def _set_busy(self, busy: bool) -> None:
        for b in self._dl_buttons.values():
            b.setEnabled(not busy)
        if hasattr(self, "btn_custom_csl"):
            self.btn_custom_csl.setEnabled(not busy)
        self.progress_bar.setVisible(busy)
        self.btn_cancel_dl.setVisible(busy)

    def _collect_current_overrides(self) -> tuple[dict[str, str], dict[str, str]]:
        urls = dict(self.settings.resource_urls)
        hashes = dict(self.settings.resource_sha256)
        for spec in RESOURCE_CATALOG:
            for part in spec.parts:
                u_ed = self._url_edits.get(part.url_key)
                if u_ed is not None:
                    u_val = u_ed.text().strip()
                    if u_val and u_val != part.default_url:
                        urls[part.url_key] = u_val
                    else:
                        urls.pop(part.url_key, None)
                h_ed = self._hash_edits.get(part.url_key)
                if h_ed is not None:
                    h_val = h_ed.text().strip()
                    if h_val and h_val.lower() != part.default_sha256.lower():
                        hashes[part.url_key] = h_val
                    else:
                        hashes.pop(part.url_key, None)
        return urls, hashes

    def _start_spec_download(self, spec: ResourceSpec) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        urls, hashes = self._collect_current_overrides()
        self.settings.resource_urls = urls
        self.settings.resource_sha256 = hashes
        if self._user_data_dir is None:
            self.settings.save()

        self._active_spec = spec
        self._active_category = spec.category
        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        self.status_lbl.setText(f"Starte Download: {spec.title}…")

        self._worker = _DownloadWorker(
            spec=spec,
            custom_urls=urls,
            custom_hashes=hashes,
            user_data_dir=self._user_data_dir,
        )
        self._worker.progressChanged.connect(self._on_progress)
        self._worker.finishedResult.connect(self._on_finished)
        self._worker.start()

    def _start_custom_csl_download(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        url = self.custom_csl_url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "CSL laden", "Bitte zuerst eine gültige .csl-URL eingeben.")
            return
        sha = self.custom_csl_sha_edit.text().strip()
        self._active_spec = None
        self._active_category = "csl"
        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        self.status_lbl.setText(f"Lade eigenen CSL-Stil von {url}…")

        self._worker = _DownloadWorker(
            custom_csl_url=url,
            custom_csl_sha256=sha,
            user_data_dir=self._user_data_dir,
        )
        self._worker.progressChanged.connect(self._on_progress)
        self._worker.finishedResult.connect(self._on_finished)
        self._worker.start()

    def _cancel_active_download(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.status_lbl.setText("Breche Download ab…")

    def _on_progress(self, received: int, total: int, label: str) -> None:
        if total > 0:
            self.progress_bar.setRange(0, 100)
            pct = min(100, int(received * 100 / total))
            self.progress_bar.setValue(pct)
            self.status_lbl.setText(f"{label}  ({received / 1024:.0f} / {total / 1024:.0f} KB — {pct} %)")
        else:
            self.progress_bar.setRange(0, 0)
            self.status_lbl.setText(f"{label}  ({received / 1024:.0f} KB)")

    def _on_finished(self, result: DownloadResult | None, err_text: str) -> None:
        self._set_busy(False)
        if err_text or result is None or not result.ok:
            self.status_lbl.setText(f"⚠ {err_text or 'Download fehlgeschlagen.'}")
            if "abgebrochen" not in (err_text or "").lower():
                QMessageBox.warning(self, "Download fehlgeschlagen", err_text or "Download fehlgeschlagen.")
            return

        self.downloaded_files.extend(result.installed_files)
        self.downloaded_categories.add(self._active_category)
        if getattr(self, "_active_spec", None) is not None:
            self._refresh_card_status(self._active_spec)

        sha_summary = ""
        if result.sha256_map:
            first_hash = next(iter(result.sha256_map.values()))
            sha_summary = f"  [SHA-256: {first_hash[:16]}…]"
        self.status_lbl.setText(f"✓ {result.message}{sha_summary}")

    def apply_theme(self, theme: Any) -> None:
        if theme is None:
            return
        btn_bg = getattr(theme, "button_bg", theme.paper_bg)
        inp_bg = getattr(theme, "input_bg", theme.paper_bg)
        inp_fg = getattr(theme, "input_fg", theme.text_fg)
        self.setStyleSheet(
            f"""
            QDialog, QScrollArea, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#resIntro, QLabel#resHint {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: {theme.toolbar_fg};
            }}
            QLineEdit {{
                background-color: {inp_bg};
                color: {inp_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(500)
        super().closeEvent(event)
