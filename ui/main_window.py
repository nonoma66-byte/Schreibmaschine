from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
)

from core.document import DjotDocument
from core.exporter import Exporter, save_imported_media
from core.i18n import tr
from core.pagination import PageProfile
from core.plugins import PluginManager
from core.project import (
    DJPR_SUFFIX,
    BookProject,
    ProjectArchiveError,
    export_project_zip,
    import_project_zip,
)
from core.regex_store import RegexPatternStore
from core.settings import AppSettings, get_default_documents_dir
from core.themes import BUILTIN_THEMES, Theme, load_all_themes
from core.typography import PROFILES
from ui.bib_dialog import BibDialog
from ui.command_palette import CommandPalette, PaletteCommand
from ui.editor import TypewriterEditor
from ui.export_dialog import ExportDialog
from ui.fach_import_dialog import FachImportDialog
from ui.glyph_picker import GlyphPickerPopup
from ui.help_dialogs import AboutDialog, SyntaxHelpDialog
from ui.import_dialog import ImportDialog
from ui.lexicon_panel import LexiconPanel
from ui.notes_panel import NotesPanel
from ui.plugin_dialog import PluginManagerDialog
from ui.project_settings_panel import ProjectSettingsPanel
from ui.project_tree import ProjectTreePanel
from ui.ruler_widgets import RulerAction
from ui.search_dialog import SearchReplaceDialog
from ui.settings_dialog import SettingsDialog
from ui.table_dialog import TableEditorDialog, find_djot_table_at_cursor
from ui.timeline_dialog import TimelineDialog
from ui.tools_panel import ToolsPanel
from ui.view_panel import ViewPanel


BEISPIEL_TEXT = """# Kapitel 1: Der Anfang

Der Regen klopfte gegen das schmale Bogenfenster. _„Er hätte längst hier sein müssen“_, murmelte der Archivar.[^1]

Auf dem Tisch lag noch immer der geöffnete Brief mit dem *roten Siegel* und dem Vermerk [très urgent]{lang=fr}. {% Hier später noch das genaue Datum prüfen %}

[^1]: Eine kleine Fußnote, die in Djot völlig entspannt funktioniert.
"""


class MainWindow(QMainWindow):
    def __init__(
        self,
        on_status=None,
        settings: AppSettings | None = None,
        themes: dict[str, Theme] | None = None,
    ):
        super().__init__()

        def _report(msg: str, progress: float):
            if callable(on_status):
                on_status(msg, progress)

        self.setWindowTitle("SchreibmaschinePY")
        self.resize(1380, 860)

        self.settings = settings if settings is not None else AppSettings.load()
        self.regex_store = RegexPatternStore()
        self.themes: dict[str, Theme] = dict(themes) if themes is not None else load_all_themes()
        self.theme: Theme = self.themes.get(
            self.settings.theme,
            self.themes.get("steampunk", BUILTIN_THEMES["papier"]),
        )

        self.project: BookProject | None = None
        self.current_doc: DjotDocument | None = None
        self._is_dirty = False
        self._loading_doc = False

        _report("Lade Schreibmaschine & Wörterbücher…", 0.38)
        # Haupt-Editor (bringt Sound, Rechtschreibung, Ghostwriter & Mechanik selbst mit)
        self.editor = TypewriterEditor()
        self.editor.set_html_to_djot_converter(self._convert_clipboard_html_to_djot)
        if self.editor.spellchecker is not None and hasattr(self.editor.spellchecker, "set_language_map"):
            self.editor.spellchecker.set_language_map(self.settings.language_dicts)

        # Zentraler Ansichten-Stapel (Editor + optionale Plugin-Views wie Jotdown-Papieransicht)
        self.center_stack = QStackedWidget()
        self.center_stack.addWidget(self.editor)
        self._view_modes: dict[str, dict] = {
            "editor": {"label": "Schreibmaschine", "widget": self.editor, "on_activate": None}
        }
        self._active_view_mode = "editor"

        _report("Baue Werkzeuge & Seitenleisten auf…", 0.60)
        # Linkes Panel: Projekt + Lexikon + Projekt-Einstellungen
        self.left_tabs = QTabWidget()
        self.left_tabs.setMinimumWidth(250)
        self.left_tabs.setMaximumWidth(380)
        self.project_tree = ProjectTreePanel()
        self.lexicon_panel = LexiconPanel()
        self.project_settings = ProjectSettingsPanel()
        self.project_settings.set_available_languages(list(self.settings.language_dicts.keys()))
        self.project_settings.set_available_themes(self.themes)
        self.project_settings.load_from_project(None, self.settings.to_dict())
        self.left_tabs.addTab(self.project_tree, "Projekt")
        self.left_tabs.addTab(self.lexicon_panel, "Lexikon")
        self.left_tabs.addTab(self.project_settings, "Einstellungen")

        # Rechtes Panel: Schreiben + Lektorat + Ansicht
        self.right_tabs = QTabWidget()
        self.right_tabs.setMinimumWidth(230)
        self.right_tabs.setMaximumWidth(340)
        self.tools_panel = ToolsPanel()
        if hasattr(self.tools_panel, "set_language_tags"):
            self.tools_panel.set_language_tags(list(self.settings.language_dicts.keys()))
        self.notes_panel = NotesPanel()
        self.view_panel = ViewPanel()
        self.right_tabs.addTab(self.tools_panel, "Schreiben")
        self.right_tabs.addTab(self.notes_panel, "Lektorat")
        self.right_tabs.addTab(self.view_panel, "Ansicht")

        # 3-Spalten-Splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.left_tabs)
        self.splitter.addWidget(self.center_stack)
        self.splitter.addWidget(self.right_tabs)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([265, 855, 260])
        self.setCentralWidget(self.splitter)

        # Popups & Dialoge
        self.search_dialog: SearchReplaceDialog | None = None
        self.command_palette = CommandPalette([], parent=self)
        self.glyph_picker = GlyphPickerPopup(parent=self)
        self.glyph_picker.glyphSelected.connect(self._insert_glyph)

        # Autosave-Timer & Debounce-Timer für Plugin-Live-Updates
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_timer.start(30_000)

        self._text_debounce_timer = QTimer(self)
        self._text_debounce_timer.setSingleShot(True)
        self._text_debounce_timer.setInterval(400)
        self._text_debounce_timer.timeout.connect(self._emit_text_changed_debounced)

        _report("Wende Theme & Oberfläche an…", 0.78)
        # Menüleiste, Statusleiste, Signale & Shortcuts
        self._setup_menubar()
        self._setup_statusbar()
        self._populate_theme_combo()
        self._wire_signals()
        self._setup_shortcuts()
        self.apply_theme(self.theme)

        self._set_menubar_visible(self.settings.show_menubar, persist=False)
        self._set_justify_preview(self.settings.justify_preview, persist=False)
        self._set_atmosphere_effects(self.settings.atmosphere_effects, persist=False)
        self._set_ambience_volume(int(round(self.settings.ambience_volume * 100)), persist=False)
        self._set_ambience_enabled(self.settings.ambience_enabled, persist=False)
        self._register_core_ruler_actions()
        self.editor.set_ruler_slots(self.settings.ruler_slots, emit_signal=False)
        self._apply_page_profile(self.project_settings.current_values())

        # Mit einem leeren, frischen Blatt starten
        self._loading_doc = True
        self.editor.setPlainText("")
        self.editor.document().setModified(False)
        self._loading_doc = False
        self._update_word_count()
        self.notes_panel.update_from_text("")
        self.editor.setFocus()

        _report("Lade Plugins…", 0.90)
        # Plugin-System initialisieren & Plugin-Themes nachziehen
        self.plugin_manager = PluginManager(self)
        is_office = getattr(self.plugin_manager, "app_mode", "publication").lower() == "office"
        if hasattr(self.editor, "set_office_mode"):
            self.editor.set_office_mode(is_office)
        self.view_panel.update_ambience_state(
            self.theme,
            atmosphere_enabled=self.editor.atmosphere_effects,
            office_mode=is_office,
        )
        self.plugin_manager.load_all(self.settings.disabled_plugins)
        self.plugin_manager.populate_menu(
            self._plugins_menu,
            on_manage=self.open_plugin_manager,
            pinned_ids=self.settings.pinned_plugins,
        )
        self.editor.refresh_ruler_caps()
        self.refresh_themes(reload_disk=False)

        # Interaktives Papier: Plugin-Hooks (hover_providers, element_handlers) & Ressourcen-Resolver
        if hasattr(self.editor, "set_plugin_manager"):
            self.editor.set_plugin_manager(self.plugin_manager)
        if hasattr(self.editor, "set_resource_resolvers"):
            self.editor.set_resource_resolvers(
                base_dirs_provider=self._editor_base_dirs,
                typst_exe_provider=self._resolve_typst_for_preview,
            )
        if hasattr(self.editor, "elementActivated"):
            self.editor.elementActivated.connect(self._on_editor_element_activated)

        if getattr(self.editor, "analyzer", None) is not None:
            self.editor.analyzer.context_changed.connect(self._on_cursor_context_changed)
            self._on_cursor_context_changed(
                self.editor.analyzer.spans_at(self.editor.textCursor().position())
            )

    def _editor_base_dirs(self) -> list[Path]:
        dirs: list[Path] = []
        if self.current_doc is not None and getattr(self.current_doc, "path", None):
            doc_dir = Path(self.current_doc.path).parent
            dirs.append(doc_dir)
            if (doc_dir.parent / "bilder").is_dir() and doc_dir.parent not in dirs:
                dirs.append(doc_dir.parent)
        if self.project is not None:
            root = getattr(self.project, "root_dir", None) or getattr(self.project, "root", None)
            if root and Path(root) not in dirs:
                dirs.append(Path(root))
        return dirs

    def _resolve_typst_for_preview(self) -> str | None:
        try:
            return Exporter(self.settings).typst_exe()
        except Exception:
            return None

    def _on_editor_element_activated(self, element_type: str, info: dict):
        """Standard-Handler für interaktive Djot-Elemente (Tabellen-Kapseln & Raw-Blöcke)."""
        if element_type == "table":
            start = info.get("start")
            if isinstance(start, int):
                cur = self.editor.textCursor()
                cur.setPosition(min(start, max(0, self.editor.document().characterCount() - 1)))
                self.editor.setTextCursor(cur)
            self.open_table_dialog()
        elif element_type == "raw_block":
            cap = info.get("capsule")
            if cap is not None and getattr(self.editor, "capsule_manager", None) is not None:
                self.editor.capsule_manager.toggle_capsule(cap)

    def _on_cursor_context_changed(self, spans: list):
        """Reicht den aktuellen Djot-Span-Kontext am Cursor an ToolsPanel und Plugins weiter."""
        if hasattr(self, "tools_panel") and hasattr(self.tools_panel, "update_active_context"):
            self.tools_panel.update_active_context(spans)
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_cursor_context_changed", spans)

    # ------------------------------------------------------------------
    # Menüleiste & Statusleiste
    # ------------------------------------------------------------------
    def _setup_menubar(self):
        mb = self.menuBar()

        m_file = mb.addMenu(tr("menu.file"))
        m_file.addAction("Neue Datei (Strg+N)", self.new_file)
        m_file.addAction("Datei öffnen… (Strg+O)", self.open_single_file)
        self._recent_files_menu = m_file.addMenu("Zuletzt geöffnete Dateien")
        m_file.addSeparator()
        m_file.addAction("Neues Buchprojekt…", self.create_new_project)
        m_file.addAction("Projekt öffnen…", lambda: self.open_project())
        m_file.addAction("Projektdatei (.djpr) öffnen…", self.open_project_file)
        self._recent_projects_menu = m_file.addMenu("Zuletzt geöffnete Projekte")
        self._act_close_project = m_file.addAction("Projekt schließen", self.close_project)
        self._act_close_project.setEnabled(False)
        self._act_create_djpr = m_file.addAction("Projektdatei (.djpr) erzeugen", self.create_project_manifest)
        self._act_create_djpr.setEnabled(False)
        self._act_export_zip = m_file.addAction("Projekt als ZIP exportieren…", self.export_project_as_zip)
        self._act_export_zip.setEnabled(False)
        m_file.addAction("Projekt aus ZIP importieren…", self.import_project_from_zip)
        m_file.addSeparator()
        m_file.addAction("Speichern (Strg+S)", lambda: self.save_current(create_snapshot=True))
        m_file.addAction("Speichern unter… (Strg+Umschalt+S)", self.save_as)
        m_file.addAction("Meilenstein sichern…", self.save_milestone)
        m_file.addSeparator()
        m_file.addAction("Importieren… (Strg+Umschalt+I)", self.open_import_dialog)
        m_file.addAction("Fachdaten importieren (TaxoLang / Cooklang)…", self.open_fach_import_dialog)
        m_file.addAction("Exportieren… (Strg+E)", self.open_export_dialog)
        m_file.addSeparator()
        m_file.addAction("Beenden", self.close)

        self._rebuild_recent_menus()

        m_edit = mb.addMenu(tr("menu.edit"))
        m_edit.addAction("Bereinigt einfügen (Djot / Text)… (Strg+Umschalt+V)", self.editor.paste_special_dialog)
        m_edit.addAction("Zeilen zusammenfassen (Strg+J)", self.join_editor_lines)
        m_edit.addSeparator()
        m_edit.addAction("Suchen & Ersetzen… (Strg+F)", lambda: self.open_search_dialog(project_mode=False))
        m_edit.addAction("Projektweit suchen… (Strg+Umschalt+H)", lambda: self.open_search_dialog(project_mode=True))
        m_edit.addSeparator()
        m_edit.addAction("Fett (*Text*) — Strg+B", lambda: self.editor.smart_toggle_inline("strong", "*", "*"))
        m_edit.addAction("Kursiv (_Text_) — Strg+I", lambda: self.editor.smart_toggle_inline("emphasis", "_", "_"))
        m_edit.addAction("Fußnote einfügen — Strg+Umschalt+F", self.editor.insert_footnote)
        m_edit.addAction("Tabelle einfügen / bearbeiten… (Strg+Umschalt+T)", self.open_table_dialog)
        m_edit.addAction("Glyphen & Sonderzeichen… (Strg+G)", self.open_glyph_picker)

        m_editorial = mb.addMenu(tr("menu.editorial"))
        m_editorial.addAction("Eingefügt {+…+} (Strg+Umschalt+E)", lambda: self.editor.smart_toggle_inline("insert", "{+", "+}"))
        m_editorial.addAction("Gestrichen {-…-} (Strg+Umschalt+X)", lambda: self.editor.smart_toggle_inline("delete", "{-", "-}"))
        m_editorial.addAction("Markiert {=…=} (Strg+Umschalt+M)", lambda: self.editor.smart_toggle_inline("mark", "{=", "=}"))
        m_editorial.addAction("Notiz {% … %} (Strg+Umschalt+N)", lambda: self.editor.wrap_selection("{% ", " %}"))

        m_view = mb.addMenu(tr("menu.view"))
        m_view.addAction("Zeilenlineal (F6)", self.toggle_ruler)
        m_view.addAction("Typenwerk (F7)", self.toggle_typebars)
        m_view.addAction("Fokus-Modus (F8)", self.toggle_focus_mode)
        m_view.addAction("Schreibmaschinen-Walze (F9)", self.toggle_typewriter_mode)
        self.act_page_breaks = QAction("Normseiten-Trenner anzeigen", self, checkable=True)
        self.act_page_breaks.setChecked(True)
        self.act_page_breaks.toggled.connect(self.editor.set_page_breaks_visible)
        m_view.addAction(self.act_page_breaks)
        self.act_justify = QAction("Blocksatz-Vorschau", self, checkable=True)
        self.act_justify.setChecked(False)
        self.act_justify.toggled.connect(self._set_justify_preview)
        m_view.addAction(self.act_justify)
        self.act_atmosphere = QAction("Atmosphäre-Effekte", self, checkable=True)
        self.act_atmosphere.setChecked(True)
        self.act_atmosphere.toggled.connect(self._set_atmosphere_effects)
        m_view.addAction(self.act_atmosphere)
        self.act_capsules = QAction("Block-Kapseln (Tabellen & Bilder einklappen)", self, checkable=True)
        self.act_capsules.setChecked(True)
        self.act_capsules.toggled.connect(self.editor.set_capsules_enabled)
        m_view.addAction(self.act_capsules)
        m_view.addAction("Kapsel am Cursor auf-/zuklappen (Strg+Umschalt+K)", self.editor.toggle_capsule_at_cursor)
        m_view.addSeparator()
        m_view.addAction("Projektbaum ein/aus (F10)", self.toggle_left_panel)
        m_view.addAction("Rechtes Panel ein/aus (F11)", self.toggle_right_panel)
        m_view.addAction("Lektorats-Tab öffnen (F12)", self.open_notes_tab)
        m_view.addAction("Menüleiste ein/aus (Strg+M)", self.toggle_menubar)

        m_tools = mb.addMenu(tr("menu.tools"))
        m_tools.addAction("Projektlexikon / Glossar… (Strg+Umschalt+L)", self.open_lexicon_tab)
        m_tools.addAction("Zeitschiene & Verlauf… (Strg+Alt+Z)", self.open_timeline_dialog)
        m_tools.addAction("Quellensammlung (.bib)…", self.open_bib_dialog)
        m_tools.addSeparator()
        m_tools.addAction("Befehlspalette… (Strg+P)", self.open_command_palette)
        m_tools.addAction("Zusatz-Ressourcen herunterladen…", lambda: self.open_resource_downloader("dicts"))
        m_tools.addAction("Programmeinstellungen… (Strg+,)", self.open_app_settings)

        self._plugins_menu = mb.addMenu("Plugins")

        m_help = mb.addMenu(tr("menu.help"))

        m_help.addAction("Djot-Syntax & Kürzel (F1)", self.open_syntax_help)
        m_help.addAction("Über SchreibmaschinePY", self.open_about_dialog)

    def _rebuild_recent_menus(self):
        """Aktualisiert die Untermenüs 'Zuletzt geöffnete Dateien' & 'Zuletzt geöffnete Projekte'."""
        # 1. Zuletzt geöffnete Dateien
        self._recent_files_menu.clear()
        recent_files = list(getattr(self.settings, "recent_files", []))[:5]
        if not recent_files:
            empty_act = self._recent_files_menu.addAction("Keine zuletzt geöffneten Dateien")
            empty_act.setEnabled(False)
        else:
            for idx, p_str in enumerate(recent_files, start=1):
                p = Path(p_str)
                parent_hint = p.parent.name
                label = f"{idx}. {p.name}" + (f"  ({parent_hint})" if parent_hint else "")
                act = self._recent_files_menu.addAction(
                    label,
                    lambda checked=False, target=p: self._open_recent_file(target),
                )
                act.setToolTip(str(p))
            self._recent_files_menu.addSeparator()
            self._recent_files_menu.addAction("Liste leeren", self._clear_recent_files)

        # 2. Zuletzt geöffnete Projekte
        self._recent_projects_menu.clear()
        recent_projects = list(getattr(self.settings, "recent_projects", []))[:5]
        if not recent_projects:
            empty_proj = self._recent_projects_menu.addAction("Keine zuletzt geöffneten Projekte")
            empty_proj.setEnabled(False)
        else:
            for idx, p_str in enumerate(recent_projects, start=1):
                p = Path(p_str)
                label = f"{idx}. {p.name}"
                act = self._recent_projects_menu.addAction(
                    label,
                    lambda checked=False, target=p: self._open_recent_project(target),
                )
                act.setToolTip(str(p))
            self._recent_projects_menu.addSeparator()
            self._recent_projects_menu.addAction("Liste leeren", self._clear_recent_projects)

    def _open_recent_file(self, path: Path):
        if not path.is_file():
            QMessageBox.warning(
                self,
                "Datei nicht gefunden",
                f"Die Datei existiert nicht mehr und wird aus der Liste entfernt:\n{path}",
            )
            self.settings.remove_recent_file(path)
            self._rebuild_recent_menus()
            return
        self.load_document(path)

    def _open_recent_project(self, folder: Path):
        if not folder.is_dir():
            QMessageBox.warning(
                self,
                "Projekt nicht gefunden",
                f"Der Projektordner existiert nicht mehr und wird aus der Liste entfernt:\n{folder}",
            )
            self.settings.remove_recent_project(folder)
            self._rebuild_recent_menus()
            return
        self.open_project(folder)

    def _clear_recent_files(self):
        self.settings.clear_recent_files()
        self._rebuild_recent_menus()

    def _clear_recent_projects(self):
        self.settings.clear_recent_projects()
        self._rebuild_recent_menus()

    def _setup_statusbar(self):
        sb = self.statusBar()
        self.status_file_lbl = QLabel("Unbenannt.dj")
        self.word_label = QLabel("S. 1/1 (0,0 NS) · 0 Wörter")
        sb.addWidget(self.status_file_lbl, stretch=1)
        sb.addPermanentWidget(self.word_label)

    def _populate_theme_combo(self):
        combo = self.view_panel.theme_combo
        combo.blockSignals(True)
        combo.clear()
        for key, theme in self.themes.items():
            combo.addItem(theme.name, userData=key)
        idx = combo.findData(self.theme.key)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    # ------------------------------------------------------------------
    # Plugin-Ansichten (QStackedWidget)
    # ------------------------------------------------------------------
    def register_view_mode(self, mode_id: str, label: str, widget, on_activate=None):
        if mode_id == "editor":
            return
        if mode_id in self._view_modes:
            self.remove_view_mode(mode_id)
        self.center_stack.addWidget(widget)
        self._view_modes[mode_id] = {
            "label": label,
            "widget": widget,
            "on_activate": on_activate,
        }

    def switch_view_mode(self, mode_id: str = "editor"):
        entry = self._view_modes.get(mode_id) or self._view_modes["editor"]
        target_id = mode_id if mode_id in self._view_modes else "editor"
        self.center_stack.setCurrentWidget(entry["widget"])
        self._active_view_mode = target_id
        on_act = entry.get("on_activate")
        if callable(on_act):
            on_act()
        if target_id == "editor":
            self.editor.setFocus()

    def toggle_view_mode(self, mode_id: str):
        if self._active_view_mode == mode_id:
            self.switch_view_mode("editor")
        else:
            self.switch_view_mode(mode_id)

    def remove_view_mode(self, mode_id: str):
        if mode_id == "editor" or mode_id not in self._view_modes:
            return
        if self._active_view_mode == mode_id:
            self.switch_view_mode("editor")
        entry = self._view_modes.pop(mode_id)
        widget = entry["widget"]
        self.center_stack.removeWidget(widget)
        widget.deleteLater()

    # ------------------------------------------------------------------
    # Signale & Shortcuts
    # ------------------------------------------------------------------
    def _wire_signals(self):
        # Editor
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.cursorPositionChanged.connect(self._update_word_count)
        self.editor.rulerSlotsChanged.connect(self._on_ruler_slots_changed)

        # Linker Projektbaum
        self.project_tree.fileSelected.connect(self.load_document)
        self.project_tree.metadataChanged.connect(self._on_metadata_changed)
        self.project_tree.letterMetadataChanged.connect(self._on_letter_metadata_changed)
        self.project_tree.sourcesRequested.connect(self.open_bib_dialog)

        # Linker Tab 2: Projektlexikon & Glossar
        lp = self.lexicon_panel
        lp.lexiconChanged.connect(self._on_lexicon_changed)
        lp.insertTermRequested.connect(self._insert_glyph)
        lp.glossaryInsertRequested.connect(self._insert_block_at_cursor)
        lp.glossaryChapterRequested.connect(self._save_glossary_as_chapter)

        # Linker Tab 3: Projekt-Einstellungen
        ps = self.project_settings
        ps.projectLanguageChanged.connect(self.editor.set_spellcheck_language)
        ps.typographyChanged.connect(self._on_typography_changed)
        ps.autosaveIntervalChanged.connect(self._on_autosave_interval_changed)
        ps.snapshotLimitChanged.connect(self._on_snapshot_limit_changed)
        ps.normseiteChanged.connect(self._apply_page_profile)
        ps.projectThemeChanged.connect(self._on_project_theme_changed)
        ps.projectExportDefaultsChanged.connect(self._on_project_export_defaults_changed)

        # Rechter Tab 1: Schreiben
        tp = self.tools_panel
        if hasattr(tp, "btn_bold"):
            tp.btn_bold.clicked.connect(lambda: self.editor.smart_toggle_inline("strong", "*", "*"))
        if hasattr(tp, "btn_italic"):
            tp.btn_italic.clicked.connect(lambda: self.editor.smart_toggle_inline("emphasis", "_", "_"))
        if hasattr(tp, "btn_sup"):
            tp.btn_sup.clicked.connect(lambda: self.editor.smart_toggle_inline("superscript", "^", "^"))
        if hasattr(tp, "btn_sub"):
            tp.btn_sub.clicked.connect(lambda: self.editor.smart_toggle_inline("subscript", "~", "~"))
        if hasattr(tp, "btn_inline_code"):
            tp.btn_inline_code.clicked.connect(lambda: self.editor.smart_toggle_inline("verbatim", "`", "`"))
        if hasattr(tp, "btn_formula"):
            tp.btn_formula.clicked.connect(lambda: self.editor.wrap_selection("$`", "`"))
        if hasattr(tp, "btn_footnote"):
            tp.btn_footnote.clicked.connect(self.editor.insert_footnote)
        if hasattr(tp, "btn_quick_note"):
            tp.btn_quick_note.clicked.connect(lambda: self.editor.wrap_selection("{% ", " %}"))
        if hasattr(tp, "btn_h1"):
            tp.btn_h1.clicked.connect(lambda: self.editor.set_heading_level(1))
        if hasattr(tp, "btn_h2"):
            tp.btn_h2.clicked.connect(lambda: self.editor.set_heading_level(2))
        if hasattr(tp, "btn_h3"):
            tp.btn_h3.clicked.connect(lambda: self.editor.set_heading_level(3))
        if hasattr(tp, "btn_div"):
            tp.btn_div.clicked.connect(
                lambda: self.editor.smart_toggle_div(
                    tp.div_class_combo.currentText().strip() if hasattr(tp, "div_class_combo") else "brief"
                )
            )
        if hasattr(tp, "btn_code_block"):
            tp.btn_code_block.clicked.connect(lambda: self.editor.insert_code_block(""))
        if hasattr(tp, "btn_quote"):
            tp.btn_quote.clicked.connect(self.editor.toggle_blockquote)
        if hasattr(tp, "btn_scene_break"):
            tp.btn_scene_break.clicked.connect(self.editor.insert_scene_break)
        if hasattr(tp, "btn_definition"):
            tp.btn_definition.clicked.connect(self.editor.insert_definition_item)
        if hasattr(tp, "btn_table"):
            tp.btn_table.clicked.connect(self.open_table_dialog)
        if hasattr(tp, "btn_lang_tag"):
            tp.btn_lang_tag.clicked.connect(self.apply_language_tag)
        if hasattr(tp, "btn_glyphs"):
            tp.btn_glyphs.clicked.connect(self.open_glyph_picker)
        if hasattr(tp, "btn_find"):
            tp.btn_find.clicked.connect(lambda: self.open_search_dialog(False))
        if hasattr(tp, "btn_find_proj"):
            tp.btn_find_proj.clicked.connect(lambda: self.open_search_dialog(True))
        if hasattr(tp, "btn_web_duden"):
            tp.btn_web_duden.clicked.connect(lambda: self.editor.lookup_web("duden"))
        if hasattr(tp, "btn_web_wikt"):
            tp.btn_web_wikt.clicked.connect(lambda: self.editor.lookup_web("wiktionary"))

        # Rechter Tab 2: Lektorat
        np = self.notes_panel
        np.jumpRequested.connect(self._jump_to_range)
        if hasattr(np, "resolveRequested"):
            np.resolveRequested.connect(self._resolve_editorial_range)
        if hasattr(np, "wrapRequested"):
            np.wrapRequested.connect(self.editor.wrap_selection)

        # Rechter Tab 3: Ansicht
        vp = self.view_panel
        vp.btn_ruler.toggled.connect(self.editor.set_ruler_visible)
        vp.btn_mech.toggled.connect(self.editor.set_typebars_visible)
        vp.btn_focus.toggled.connect(self.editor.set_focus_mode)
        vp.btn_typewriter.toggled.connect(self.editor.set_typewriter_mode)
        vp.btn_sound.toggled.connect(self.editor.set_sound_enabled)
        vp.btn_sidebar.toggled.connect(self._set_left_panel_visible)
        vp.chk_justify.toggled.connect(self._set_justify_preview)
        vp.chk_atmosphere.toggled.connect(self._set_atmosphere_effects)
        vp.chk_ambience.toggled.connect(self._set_ambience_enabled)
        vp.slider_ambience_vol.valueChanged.connect(self._set_ambience_volume)
        vp.btn_zoom_out.clicked.connect(self.editor.zoom_out)
        vp.btn_zoom_reset.clicked.connect(self.editor.reset_zoom)
        vp.btn_zoom_in.clicked.connect(self.editor.zoom_in)
        vp.theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        vp.btn_spellcheck.toggled.connect(self.editor.set_spellcheck_enabled)
        vp.btn_ghostwriter.toggled.connect(self.editor.set_ghostwriter_enabled)
        vp.btn_new_proj.clicked.connect(self.create_new_project)
        vp.btn_open_proj.clicked.connect(lambda: self.open_project())
        vp.btn_save.clicked.connect(lambda: self.save_current(create_snapshot=True))
        vp.btn_milestone.clicked.connect(self.save_milestone)
        vp.btn_palette.clicked.connect(self.open_command_palette)
        vp.btn_settings.clicked.connect(self.open_app_settings)
        vp.btn_help.clicked.connect(self.open_syntax_help)
        vp.btn_menubar.toggled.connect(self._set_menubar_visible)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_file)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_single_file)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=lambda: self.save_current(create_snapshot=True))
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, activated=self.save_as)
        QShortcut(QKeySequence("Ctrl+E"), self, activated=self.open_export_dialog)
        QShortcut(QKeySequence("Ctrl+Shift+I"), self, activated=self.open_import_dialog)
        QShortcut(QKeySequence("Ctrl+Shift+V"), self, activated=self.editor.paste_special_dialog)
        QShortcut(QKeySequence("Ctrl+J"), self, activated=self.join_editor_lines)
        QShortcut(QKeySequence("Ctrl+Shift+T"), self, activated=self.open_table_dialog)
        QShortcut(QKeySequence("Ctrl+Shift+L"), self, activated=self.open_lexicon_tab)
        QShortcut(QKeySequence("Ctrl+Alt+Z"), self, activated=self.open_timeline_dialog)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self.open_app_settings)
        QShortcut(QKeySequence("Ctrl+P"), self, activated=self.open_command_palette)
        QShortcut(QKeySequence("Ctrl+G"), self, activated=self.open_glyph_picker)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_menubar)

        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.open_search_dialog(False))
        QShortcut(QKeySequence("Ctrl+H"), self, activated=lambda: self.open_search_dialog(False))
        QShortcut(QKeySequence("Ctrl+Shift+H"), self, activated=lambda: self.open_search_dialog(True))

        QShortcut(QKeySequence("Ctrl+B"), self, activated=lambda: self.editor.smart_toggle_inline("strong", "*", "*"))
        QShortcut(QKeySequence("Ctrl+I"), self, activated=lambda: self.editor.smart_toggle_inline("emphasis", "_", "_"))
        QShortcut(QKeySequence("Ctrl+Alt+H"), self, activated=lambda: self.editor.smart_toggle_inline("superscript", "^", "^"))
        QShortcut(QKeySequence("Ctrl+Alt+T"), self, activated=lambda: self.editor.smart_toggle_inline("subscript", "~", "~"))
        QShortcut(QKeySequence("Ctrl+Shift+F"), self, activated=self.editor.insert_footnote)

        QShortcut(QKeySequence("Ctrl+Shift+E"), self, activated=lambda: self.editor.smart_toggle_inline("insert", "{+", "+}"))
        QShortcut(QKeySequence("Ctrl+Shift+X"), self, activated=lambda: self.editor.smart_toggle_inline("delete", "{-", "-}"))
        QShortcut(QKeySequence("Ctrl+Shift+M"), self, activated=lambda: self.editor.smart_toggle_inline("mark", "{=", "=}"))
        QShortcut(QKeySequence("Ctrl+Shift+N"), self, activated=lambda: self.editor.wrap_selection("{% ", " %}"))

        for lvl in range(1, 7):
            QShortcut(
                QKeySequence(f"Ctrl+{lvl}"),
                self,
                activated=lambda level=lvl: self.editor.set_heading_level(level),
            )

        QShortcut(QKeySequence("Ctrl++"), self, activated=self.editor.zoom_in)
        QShortcut(QKeySequence("Ctrl+-"), self, activated=self.editor.zoom_out)
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.editor.reset_zoom)

        QShortcut(QKeySequence("F1"), self, activated=self.open_syntax_help)
        QShortcut(QKeySequence("F6"), self, activated=self.toggle_ruler)
        QShortcut(QKeySequence("F7"), self, activated=self.toggle_typebars)
        QShortcut(QKeySequence("F8"), self, activated=self.toggle_focus_mode)
        QShortcut(QKeySequence("F9"), self, activated=self.toggle_typewriter_mode)
        QShortcut(QKeySequence("F10"), self, activated=self.toggle_left_panel)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_right_panel)
        QShortcut(QKeySequence("F12"), self, activated=self.open_notes_tab)

    # ------------------------------------------------------------------
    # Projekt- & Dokument-Verwaltung
    # ------------------------------------------------------------------
    def _confirm_discard_or_save(self) -> bool:
        """Fragt bei ungesicherten Änderungen nach. Liefert False bei Abbruch."""
        if not self._is_dirty:
            return True
        name = self.current_doc.path.name if self.current_doc is not None else "Unbenannt.dj"
        res = QMessageBox.question(
            self,
            "Ungesicherte Änderungen",
            f"Das Dokument „{name}“ enthält ungesicherte Änderungen.\nMöchtest du sie vorher speichern?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if res == QMessageBox.StandardButton.Cancel:
            return False
        if res == QMessageBox.StandardButton.Save:
            self.save_current(create_snapshot=True)
            if self._is_dirty:
                # Nutzer hat den Speichern-Dialog abgebrochen
                return False
        return True

    def new_file(self):
        """Erstellt eine neue, leere Einzeldatei im Editor."""
        if not self._confirm_discard_or_save():
            return

        self._loading_doc = True
        try:
            self.current_doc = None
            self.editor.setPlainText("")
            if hasattr(self.editor, "_update_document_margins"):
                self.editor._update_document_margins()
            self.editor.viewport().update()
            self._is_dirty = False
            self.project_tree.show_document_metadata(None)
        finally:
            self._loading_doc = False

        self.status_file_lbl.setText("Unbenannt.dj")
        self._update_word_count()
        self.notes_panel.update_from_text("")
        self._update_window_title()
        self.editor.setFocus()
        self.statusBar().showMessage("Neue Datei erstellt.", 2500)

    def _default_dialog_dir(self, *, prefer_project_parent: bool = False) -> Path:
        """Ermittelt den sinnvollsten Startordner für Dateidialoge (Fallback: Dokumente-Ordner)."""
        if prefer_project_parent:
            if self.project is not None:
                project_root = getattr(self.project, "root_dir", self.project.root)
                parent = project_root.parent
                if parent.is_dir():
                    return parent
                if project_root.is_dir():
                    return project_root
            return get_default_documents_dir()

        if self.current_doc is not None and self.current_doc.path.parent.is_dir():
            return self.current_doc.path.parent
        if self.project is not None:
            project_root = getattr(self.project, "root_dir", self.project.root)
            if project_root.is_dir():
                return project_root
        return get_default_documents_dir()

    def create_new_project(self):
        if not self._confirm_discard_or_save():
            return
        start_dir = str(self._default_dialog_dir(prefer_project_parent=True))
        parent_dir = QFileDialog.getExistingDirectory(
            self, "Ordner für das neue Buchprojekt wählen", start_dir
        )
        if not parent_dir:
            return
        title, ok = QInputDialog.getText(self, "Neues Buchprojekt", "Titel des Projekts:")
        if not ok or not title.strip():
            return
        safe_dir = "".join(c if c.isalnum() or c in ("-", "_", " ") else "_" for c in title.strip()).strip()
        target_dir = Path(parent_dir) / (safe_dir or "Neues_Buchprojekt")
        self.project = BookProject.create(target_dir, title=title.strip())
        self._load_project_into_ui()

    def open_project(self, folder_path: Path | str | bool | None = None):
        if not self._confirm_discard_or_save():
            return
        if not folder_path or isinstance(folder_path, bool):
            start_dir = str(self._default_dialog_dir(prefer_project_parent=True))
            folder = QFileDialog.getExistingDirectory(self, "Buchprojekt-Ordner öffnen", start_dir)
            if not folder:
                return
            target = Path(folder)
        else:
            target = Path(folder_path)

        try:
            self.project = BookProject.load(target)
        except Exception as exc:
            QMessageBox.critical(self, "Projekt öffnen", f"Projekt konnte nicht geladen werden:\n{exc}")
            return
        self._load_project_into_ui()

    def open_project_file(self):
        """Öffnet ein Buchprojekt direkt über seine .djpr-Projektdatei."""
        if not self._confirm_discard_or_save():
            return
        start_dir = str(self._default_dialog_dir(prefer_project_parent=True))
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Projektdatei (.djpr) öffnen",
            start_dir,
            "SchreibmaschinePY-Projekte (*.djpr);;Alle Dateien (*)",
        )
        if not path_str:
            return
        self.open_project(Path(path_str))

    def create_project_manifest(self):
        """Erzeugt oder aktualisiert die .djpr-Projektdatei für das aktuell geöffnete Projekt."""
        if self.project is None:
            QMessageBox.information(self, "Projektdatei (.djpr)", "Es ist derzeit kein Buchprojekt geöffnet.")
            return
        try:
            manifest_path = self.project.write_djpr_manifest()
        except OSError as exc:
            QMessageBox.critical(self, "Projektdatei (.djpr)", f"Konnte .djpr-Datei nicht schreiben:\n{exc}")
            return
        self.statusBar().showMessage(f"Projektdatei gespeichert: {manifest_path.name}", 3500)
        QMessageBox.information(
            self,
            "Projektdatei (.djpr) erstellt",
            f"Die Projektdatei wurde gespeichert:\n{manifest_path}\n\n"
            "Du kannst das Projekt künftig direkt über diese Datei öffnen.",
        )

    def export_project_as_zip(self):
        """Exportiert das aktuelle Buchprojekt (ohne .snapshots/ und Caches) als portables .zip-Archiv."""
        if self.project is None:
            QMessageBox.information(self, "Projekt als ZIP exportieren", "Es ist derzeit kein Buchprojekt geöffnet.")
            return

        if self._is_dirty and self.current_doc is not None:
            self.save_current(create_snapshot=False)

        default_name = f"{self.project.djpr_path.stem}.zip"
        default_out = str(self._default_dialog_dir(prefer_project_parent=True) / default_name)
        zip_str, _ = QFileDialog.getSaveFileName(
            self,
            "Buchprojekt als ZIP exportieren",
            default_out,
            "ZIP-Archive (*.zip);;Alle Dateien (*)",
        )
        if not zip_str:
            return

        try:
            created = export_project_zip(self.project, Path(zip_str))
        except (ProjectArchiveError, OSError) as exc:
            QMessageBox.critical(self, "ZIP-Export fehlgeschlagen", str(exc))
            return

        self.statusBar().showMessage(f"Projekt exportiert: {created.name}", 4000)
        QMessageBox.information(
            self,
            "Projekt als ZIP exportiert",
            f"Das Buchprojekt wurde portabel gesichert:\n{created}\n\n"
            "Hinweis: Interne .snapshots/-Sicherungen und temporäre Dateien wurden ausgeschlossen.",
        )

    def import_project_from_zip(self):
        """Assistent zum sicheren Entpacken und Öffnen eines exportierten Projekt-ZIPs."""
        if not self._confirm_discard_or_save():
            return

        zip_str, _ = QFileDialog.getOpenFileName(
            self,
            "Projekt-ZIP zum Importieren wählen",
            str(get_default_documents_dir()),
            "ZIP-Archive (*.zip);;Alle Dateien (*)",
        )
        if not zip_str:
            return
        zip_path = Path(zip_str)

        parent_str = QFileDialog.getExistingDirectory(
            self,
            "Zielordner für das entpackte Buchprojekt wählen",
            str(self._default_dialog_dir(prefer_project_parent=True)),
        )
        if not parent_str:
            return
        parent_dir = Path(parent_str)

        suggested = zip_path.stem.strip() or "Importiertes_Projekt"
        folder_name, ok = QInputDialog.getText(
            self,
            "Projektordner benennen",
            "Name des neuen Projektordners im Zielverzeichnis:",
            text=suggested,
        )
        if not ok or not folder_name.strip():
            return

        safe_dir = "".join(c if c.isalnum() or c in ("-", "_", " ") else "_" for c in folder_name.strip()).strip()
        target_dir = parent_dir / (safe_dir or "Importiertes_Projekt")

        if target_dir.exists() and any(target_dir.iterdir()):
            QMessageBox.warning(
                self,
                "Zielordner nicht leer",
                f"Der Ordner existiert bereits und ist nicht leer:\n{target_dir}\n\n"
                "Um vorhandene Dateien nicht zu überschreiben, wurde der Import abgebrochen. "
                "Bitte wähle einen anderen Ordnernamen.",
            )
            return

        try:
            project_root = import_project_zip(zip_path, target_dir, allow_overwrite=False)
        except (ProjectArchiveError, OSError) as exc:
            QMessageBox.critical(self, "ZIP-Import fehlgeschlagen", str(exc))
            return

        answer = QMessageBox.question(
            self,
            "Projekt importiert",
            f"Das Buchprojekt wurde erfolgreich entpackt:\n{project_root}\n\nMöchtest du es jetzt direkt öffnen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.open_project(project_root)

    def close_project(self):
        """Schließt das aktuelle Buchprojekt und wechselt zurück in den Einzeldatei-Modus."""
        if self.project is None:
            return
        if not self._confirm_discard_or_save():
            return

        self.project = None
        self.current_doc = None
        self.project_tree.set_project(None)
        self.project_tree.show_document_metadata(None)
        self.project_settings.load_from_project(None, self.settings.to_dict())
        self._apply_page_profile(self.project_settings.current_values())
        self._apply_effective_theme()
        self._act_close_project.setEnabled(False)
        self._act_create_djpr.setEnabled(False)
        self._act_export_zip.setEnabled(False)

        self._loading_doc = True
        try:
            self.editor.setPlainText("")
            self._is_dirty = False
        finally:
            self._loading_doc = False

        self.status_file_lbl.setText("Unbenannt.dj")
        self._update_word_count()
        self.notes_panel.update_from_text("")
        self._update_window_title()
        self.editor.setFocus()
        self.statusBar().showMessage("Projekt geschlossen.", 2500)

    def _load_project_into_ui(self):
        if not self.project:
            return
        project_root = getattr(self.project, "root_dir", self.project.root)
        self.project_tree.set_project(self.project)
        self.project_settings.set_available_themes(self.themes)
        self.project_settings.load_from_project(project_root, self.settings.to_dict())
        self._apply_page_profile(self.project_settings.current_values())
        self._set_left_panel_visible(True)
        self._act_close_project.setEnabled(True)
        self._act_create_djpr.setEnabled(True)
        self._act_export_zip.setEnabled(True)

        self.settings.add_recent_project(project_root)
        self._rebuild_recent_menus()

        dict_file = project_root / "woerterbuch.txt"
        all_files = [self.project.manuscript_dir / c for c in self.project.chapters] + [
            self.project.notes_dir / n for n in self.project.notes
        ]
        self.editor.set_project_context(dict_file, [p for p in all_files if p.exists()])

        # Projektlexikon laden (füttert Ghostwriter & Rechtschreibprüfung via Signal)
        self.lexicon_panel.load_project_lexicon(project_root)

        if self.project.chapters:
            first_path = self.project.manuscript_dir / self.project.chapters[0]
            if first_path.exists():
                self.load_document(first_path)
        self._apply_effective_theme()
        self._update_window_title()

        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_project_opened", self.project)

    def open_single_file(self):
        if not self._confirm_discard_or_save():
            return
        start_dir = str(self._default_dialog_dir())

        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Djot- oder Projektdatei öffnen",
            start_dir,
            "Djot- & Projektdateien (*.dj *.djpr *.md *.txt);;Djot-Dateien (*.dj);;Projektdateien (*.djpr);;Alle Dateien (*)",
        )
        if not path_str:
            return
        chosen = Path(path_str)
        if chosen.suffix.lower() == DJPR_SUFFIX:
            self.open_project(chosen)
        else:
            self.load_document(chosen)

    def load_document(self, path: Path):
        if self._is_dirty and self.current_doc is not None:
            self.save_current(create_snapshot=True)
        try:
            doc = DjotDocument.load(path)
        except OSError as exc:
            QMessageBox.critical(self, "Fehler beim Öffnen", str(exc))
            return

        self._loading_doc = True
        try:
            self.current_doc = doc
            self.editor.setPlainText(doc.body)
            if hasattr(self.editor, "_update_document_margins"):
                self.editor._update_document_margins()
            self.editor.viewport().update()
            self._is_dirty = False
            self.project_tree.show_document_metadata(doc)
        finally:
            self._loading_doc = False

        self.settings.add_recent_file(doc.path)
        self._rebuild_recent_menus()

        self.status_file_lbl.setText(doc.path.name)
        self._update_word_count()
        self.notes_panel.update_from_text(doc.body)
        self._apply_effective_theme()
        self._update_window_title()
        self.editor.setFocus()

        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_document_opened", self.current_doc)

    def save_current(self, create_snapshot: bool = False):
        was_unnamed = self.current_doc is None
        if self.current_doc is None:
            default_save = str(self._default_dialog_dir() / "dokument.dj")
            path_str, _ = QFileDialog.getSaveFileName(
                self, "Djot-Datei speichern", default_save, "Djot-Dateien (*.dj);;Alle Dateien (*)"
            )
            if not path_str:
                return
            self.current_doc = DjotDocument(path=Path(path_str))

        self.current_doc.body = self.editor.toPlainText()
        try:
            self.current_doc.save()
            self._is_dirty = False
            self.editor.document().setModified(False)
            if was_unnamed:
                self.settings.add_recent_file(self.current_doc.path)
                self._rebuild_recent_menus()
                self.status_file_lbl.setText(self.current_doc.path.name)
            if create_snapshot and self.project:
                self.project.create_snapshot(self.current_doc.path)
            if self.project:
                self.project_tree.refresh_tree()
            self._update_window_title()
            self.statusBar().showMessage(f"Gespeichert: {self.current_doc.path.name}", 2500)
            if hasattr(self, "plugin_manager"):
                self.plugin_manager.emit("on_document_saved", self.current_doc)
        except OSError as exc:
            QMessageBox.critical(self, "Fehler beim Speichern", str(exc))

    def save_as(self):
        """Speichert das aktuelle Dokument unter einem neuen Dateinamen."""
        default_path = (
            str(self.current_doc.path)
            if self.current_doc is not None
            else str(self._default_dialog_dir() / "dokument.dj")
        )
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Djot-Datei speichern unter",
            default_path,
            "Djot-Dateien (*.dj);;Markdown (*.md);;Text (*.txt);;Alle Dateien (*)",
        )
        if not path_str:
            return

        new_path = Path(path_str)
        old_meta = dict(self.current_doc.metadata) if self.current_doc is not None else {}
        old_tags = list(self.current_doc.tags) if self.current_doc is not None else []
        self.current_doc = DjotDocument(
            path=new_path,
            body=self.editor.toPlainText(),
            metadata=old_meta,   # deinen bestehenden Variablennamen hier beibehalten
        )
        self.current_doc.tags = old_tags
        try:
            self.current_doc.save()
            self._is_dirty = False
            self.editor.document().setModified(False)
            self.settings.add_recent_file(self.current_doc.path)
            self._rebuild_recent_menus()
            self.project_tree.show_document_metadata(self.current_doc)
            if self.project:
                self.project_tree.refresh_tree()
            self.status_file_lbl.setText(self.current_doc.path.name)
            self._update_window_title()
            self.statusBar().showMessage(f"Gespeichert unter: {self.current_doc.path.name}", 3000)
            if hasattr(self, "plugin_manager"):
                self.plugin_manager.emit("on_document_saved", self.current_doc)
        except OSError as exc:
            QMessageBox.critical(self, "Fehler beim Speichern", str(exc))

    def save_milestone(self):
        if not self.project or not self.current_doc:
            QMessageBox.information(self, "Meilenstein", "Bitte öffne zuerst ein Buchprojekt und eine Datei.")
            return
        label, ok = QInputDialog.getText(self, "Meilenstein sichern", "Kurze Bezeichnung (z. B. vor_umbau):")
        if not ok or not label.strip():
            return
        self.save_current(create_snapshot=False)
        snap = self.project.create_snapshot(self.current_doc.path, milestone_label=label.strip())
        if snap:
            self.statusBar().showMessage(f"Meilenstein gesichert: {snap.name}", 4000)

    def _autosave(self):
        if self._is_dirty and self.current_doc is not None:
            self.save_current(create_snapshot=False)
            self.statusBar().showMessage("Automatisch gespeichert", 2000)

    # ------------------------------------------------------------------
    # Text-, Metadaten- & Einstellungs-Events
    # ------------------------------------------------------------------
    def _on_text_changed(self):
        if not self._loading_doc and self.editor.document().isModified():
            self._is_dirty = True
            self._update_window_title()
            self._text_debounce_timer.start()
        self._update_word_count()
        self.notes_panel.update_from_text(self.editor.toPlainText())

    def _emit_text_changed_debounced(self):
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_text_changed_debounced", self.editor.toPlainText())

    def _on_metadata_changed(self, title: str, status: str, tags: list):
        if not self.current_doc:
            return
        if title:
            self.current_doc.metadata["titel"] = title
        else:
            self.current_doc.metadata.pop("titel", None)
        self.current_doc.metadata["status"] = status
        self.current_doc.tags = tags
        self.save_current(create_snapshot=False)
        if self.project:
            self.project_tree.refresh_tag_filter()
            self.project_tree.refresh_tree()

    def _on_letter_metadata_changed(self, data: dict):
        if self.current_doc is None:
            return
        for key, val in data.items():
            if val:
                self.current_doc.metadata[key] = val
            else:
                self.current_doc.metadata.pop(key, None)
        self._is_dirty = True
        self.save_current(create_snapshot=False)

    def _on_typography_changed(self, key: str):
        if key in PROFILES:
            self.editor.set_typography_profile(PROFILES[key])

    def _on_autosave_interval_changed(self, seconds: int):
        if seconds > 0:
            self.autosave_timer.start(seconds * 1000)
        else:
            self.autosave_timer.stop()

    def _on_snapshot_limit_changed(self, limit: int):
        if self.project and hasattr(self.project, "max_snapshots"):
            self.project.max_snapshots = limit

    def _on_project_theme_changed(self, theme_key: str):
        if self.project is not None:
            self.project.theme = (theme_key or "").strip()
        self._apply_effective_theme()

    def _on_project_export_defaults_changed(self, export_defaults: dict):
        if self.project is not None:
            self.project.export_defaults = dict(export_defaults or {})

    def _apply_page_profile(self, vals: dict):
        g_norm = self.settings.normseite
        use_custom = bool(vals.get("custom_normseite", False))
        mode = str(vals.get("page_mode", "normseite"))

        if use_custom:
            chars_per_page = int(vals.get("chars_per_page", 1800))
            letter_first = int(vals.get("letter_first_page_chars", 1200))
            letter_follow = chars_per_page
        else:
            chars_per_page = int(g_norm.get("chars_per_page", 1800))
            letter_first = int(g_norm.get("letter_first_page_chars", 1200))
            letter_follow = int(g_norm.get("letter_follow_page_chars", 1800))

        self.editor.set_page_profile(
            PageProfile(
                mode=mode,
                chars_per_page=chars_per_page,
                letter_first_page_chars=letter_first,
                letter_follow_page_chars=letter_follow,
            )
        )
        self._update_word_count()

    def _update_word_count(self):
        text = self.editor.toPlainText()
        words = len(text.split())
        stats = self.editor.get_pagination_stats()
        exact_str = f"{stats.exact_pages:.1f}".replace(".", ",")

        if stats.mode == "brief":
            page_info = f"Brief S. {stats.current_page}/{stats.total_pages}"
        else:
            page_info = f"S. {stats.current_page}/{stats.total_pages} ({exact_str} NS)"

        self.word_label.setText(f"{page_info} · {words} Wörter")

    def _update_window_title(self):
        star = " *" if self._is_dirty else ""
        doc_name = self.current_doc.title if self.current_doc else "Unbenannt.dj"
        if self.project:
            self.setWindowTitle(f"SchreibmaschinePY — {self.project.title} — {doc_name}{star}")
        else:
            self.setWindowTitle(f"SchreibmaschinePY — {doc_name}{star}")

    # ------------------------------------------------------------------
    # Lexikon, Glossar & Zeitschiene
    # ------------------------------------------------------------------
    def _on_lexicon_changed(self, terms: list[str]):
        if not terms:
            return
        # 1. Ghostwriter mit Lexikon-Begriffen & Aliasen erweitern
        completer = getattr(self.editor, "completer", None)
        if completer is not None:
            existing = set(getattr(completer, "priority_words", set()))
            existing.update(terms)
            if hasattr(completer, "set_priority_words"):
                completer.set_priority_words(existing)

        # 2. Rechtschreibprüfung: Lexikon-Begriffe direkt im Speicher akzeptieren
        sc = getattr(self.editor, "spellchecker", None)
        if sc is not None and hasattr(sc, "project_words"):
            sc.project_words.update(t.casefold() for t in terms if t)
            if hasattr(sc, "_cache"):
                sc._cache.clear()
            if hasattr(self.editor, "highlighter"):
                self.editor.highlighter.rehighlight()

    def _insert_block_at_cursor(self, djot_block: str):
        if not djot_block.strip():
            return
        cursor = self.editor.textCursor()
        full_text = self.editor.toPlainText()
        prefix = "" if (cursor.position() == 0 or full_text[:cursor.position()].endswith("\n\n")) else "\n\n"
        cursor.beginEditBlock()
        cursor.insertText(f"{prefix}{djot_block}\n")
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def _save_glossary_as_chapter(self, djot_text: str):
        if self.project is None:
            return
        target = self.project.manuscript_dir / "glossar.dj"
        if target.exists():
            ans = QMessageBox.question(
                self,
                "Glossar aktualisieren",
                "Die Datei „glossar.dj“ existiert bereits im Projekt.\nSoll ihr Inhalt aktualisiert werden?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            doc = DjotDocument.load(target)
        else:
            target = self.project.add_file("glossar.dj", is_note=False, title="Glossar")
            doc = DjotDocument.load(target)

        doc.body = djot_text
        doc.save()

        if self.current_doc is not None and self.current_doc.path.resolve() == target.resolve():
            self._is_dirty = False

        self.project_tree.refresh_tag_filter()
        self.project_tree.refresh_tree()
        self.load_document(target)
        self.statusBar().showMessage("Glossar in glossar.dj aktualisiert.", 3000)

    def open_lexicon_tab(self):
        self._set_left_panel_visible(True)
        self.left_tabs.setCurrentWidget(self.lexicon_panel)
        self.lexicon_panel.focus_search()

    def open_timeline_dialog(self):
        if self.project is None:
            QMessageBox.information(
                self,
                "Zeitschiene",
                "Bitte öffne oder erstelle zuerst ein Buchprojekt, um die Zeitschiene zu nutzen.",
            )
            return
        project_root = getattr(self.project, "root_dir", self.project.root)
        lex_terms = [e.term for e in self.lexicon_panel.lexicon.entries]
        dlg = TimelineDialog(
            project_root=project_root,
            chapters=list(self.project.chapters),
            lexicon_terms=lex_terms,
            parent=self,
        )
        dlg.chapterJumpRequested.connect(self._jump_to_project_chapter)
        dlg.timelineInsertRequested.connect(self._insert_block_at_cursor)
        dlg.exec()

    def _jump_to_project_chapter(self, filename: str):
        if self.project is None or not filename:
            return
        target = self.project.manuscript_dir / filename
        if target.exists():
            self.load_document(target)
            self.statusBar().showMessage(f"Kapitel geöffnet: {filename}", 2500)
        else:
            QMessageBox.warning(self, "Kapitel nicht gefunden", f"Die Datei „{filename}“ wurde nicht gefunden.")

    # ------------------------------------------------------------------
    # Lektorat, Suche, Glyphen, Tabellen, Import, Export, Plugins & Einstellungen
    # ------------------------------------------------------------------
    def _jump_to_range(self, start: int, end: int):
        cursor = self.editor.textCursor()
        doc_len = max(0, self.editor.document().characterCount() - 1)
        cursor.setPosition(max(0, min(start, doc_len)))
        cursor.setPosition(max(0, min(end, doc_len)), QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        self.editor.setFocus()

    def _resolve_editorial_range(self, start: int, end: int, replacement: str):
        cursor = self.editor.textCursor()
        doc_len = max(0, self.editor.document().characterCount() - 1)
        cursor.setPosition(max(0, min(start, doc_len)))
        cursor.setPosition(max(0, min(end, doc_len)), QTextCursor.MoveMode.KeepAnchor)
        cursor.beginEditBlock()
        cursor.insertText(replacement)
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def _convert_clipboard_html_to_djot(self, html_snippet: str) -> str:
        return Exporter(
            self.settings,
            plugin_manager=getattr(self, "plugin_manager", None),
        ).html_to_djot(html_snippet)

    def open_fach_import_dialog(self):
        """Öffnet den JSON-Fach-Import-Dialog für TaxoLang (.taxo) & Cooklang (.cook)."""
        init_dir = None
        if self.project is not None:
            init_dir = getattr(self.project, "root_dir", None) or getattr(self.project, "root", None)
        elif self.current_doc is not None and getattr(self.current_doc, "path", None):
            init_dir = Path(self.current_doc.path).parent

        dlg = FachImportDialog(self, initial_dir=init_dir)
        if not dlg.exec() or not dlg.result_djot.strip():
            return

        if dlg.insert_mode == "new_doc":
            if not self._confirm_discard_or_save():
                return
            self.current_doc = None
            self.editor.setPlainText(dlg.result_djot)
            self._is_dirty = True
            self._update_window_title()
        else:
            self._insert_block_at_cursor(dlg.result_djot)

        self.statusBar().showMessage("Fachdaten als Djot übernommen.", 4000)

    def open_import_dialog(self):
        dlg = ImportDialog(
            settings=self.settings,
            project=self.project,
            parent=self,
            plugin_manager=getattr(self, "plugin_manager", None),
        )
        if not dlg.exec():
            return

        djot_text = dlg.result_djot
        media_files = dict(getattr(dlg, "result_media", {}) or {})
        title = dlg.result_title

        if dlg.result_mode in ("chapter", "note") and self.project is not None:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            djot_text, img_cnt = save_imported_media(djot_text, media_files, proj_root)
            is_note = dlg.result_mode == "note"
            safe_slug = "".join(c.lower() if c.isalnum() else "_" for c in title).strip("_") or "import"
            prefix = "" if is_note else f"{len(self.project.chapters) + 1:02d}_"
            path = self.project.add_file(f"{prefix}{safe_slug}.dj", is_note=is_note, title=title)
            doc = DjotDocument.load(path)
            doc.body = djot_text
            doc.save()
            self.project_tree.refresh_tag_filter()
            self.project_tree.refresh_tree()
            self.load_document(path)
            img_hint = f" ({img_cnt} Bild(er) nach bilder/)" if img_cnt else ""
            self.statusBar().showMessage(f"Importiert als {path.name}{img_hint}", 4000)

        elif dlg.result_mode == "new_file":
            default_name = "".join(c.lower() if c.isalnum() else "_" for c in title).strip("_") or "import"
            default_out = str(self._default_dialog_dir() / f"{default_name}.dj")
            out_str, _ = QFileDialog.getSaveFileName(
                self, "Importiertes Djot speichern", default_out, "Djot-Dateien (*.dj);;Alle Dateien (*)"
            )
            if not out_str:
                return
            out_path = Path(out_str)
            djot_text, img_cnt = save_imported_media(djot_text, media_files, out_path.parent)
            doc = DjotDocument(path=out_path, body=djot_text, metadata={"titel": title, "status": "entwurf"})
            doc.save()
            self.load_document(doc.path)
            img_hint = f" ({img_cnt} Bild(er) nach bilder/)" if img_cnt else ""
            self.statusBar().showMessage(f"Importiert nach {doc.path.name}{img_hint}", 4000)

        else:
            img_cnt = 0
            if media_files:
                media_base: Path | None = None
                if self.project is not None:
                    media_base = getattr(self.project, "root_dir", self.project.root)
                elif self.current_doc is not None and self.current_doc.path:
                    media_base = self.current_doc.path.parent
                else:
                    chosen_dir = QFileDialog.getExistingDirectory(
                        self,
                        "Zielordner für importierte Bilder (legt bilder/ an)",
                        str(self._default_dialog_dir()),
                    )
                    if chosen_dir:
                        media_base = Path(chosen_dir)
                if media_base is not None:
                    djot_text, img_cnt = save_imported_media(djot_text, media_files, media_base)
            self.editor.textCursor().insertText(djot_text)
            self.editor.setFocus()
            img_hint = f" ({img_cnt} Bild(er) nach bilder/)" if img_cnt else ""
            self.statusBar().showMessage(f"Importierten Text am Cursor eingefügt{img_hint}.", 4000)

    def open_bib_dialog(self):
        bib_file = None
        if self.project is not None:
            root = getattr(self.project, "root_dir", self.project.root)
            bib_file = root / "literatur.bib"
        elif self.current_doc is not None:
            bib_file = self.current_doc.path.parent / "literatur.bib"

        dlg = BibDialog(bib_file, parent=self)
        dlg.citationInserted.connect(self._insert_glyph)
        dlg.exec()

    def open_export_dialog(self):
        if self._is_dirty and self.current_doc is not None:
            self.save_current(create_snapshot=False)
        lang = str(self.project_settings.current_values().get("language", "de"))
        dlg = ExportDialog(
            settings=self.settings,
            current_text=self.editor.toPlainText(),
            current_doc=self.current_doc,
            project=self.project,
            project_lang=lang,
            parent=self,
            plugin_manager=getattr(self, "plugin_manager", None),
        )
        dlg.jumpToLocationRequested.connect(self._jump_to_export_error)
        dlg.exec()
        self.project_tree.show_document_metadata(self.current_doc)

    def _jump_to_export_error(self, chapter_path: Path | None, line_1based: int, matched_text: str):
        """Springt nach einem Typst-Exportfehler zur zugeordneten Zeile (ggf. inkl. Kapitelwechsel)."""
        if chapter_path is not None:
            if self.current_doc is None or self.current_doc.path != chapter_path:
                if chapter_path.exists():
                    self.load_document(chapter_path)

        doc = self.editor.document()
        total_blocks = max(1, doc.blockCount())
        target_idx = max(0, min(total_blocks - 1, line_1based - 1))

        # Falls führende Leerzeilen im Kapitel-Strip eine kleine Verschiebung erzeugt haben, per matched_text nachjustieren
        needle = (matched_text or "").strip()
        if needle and needle not in doc.findBlockByNumber(target_idx).text():
            for delta in range(1, 8):
                for cand in (target_idx + delta, target_idx - delta):
                    if 0 <= cand < total_blocks and needle in doc.findBlockByNumber(cand).text():
                        target_idx = cand
                        break
                else:
                    continue
                break

        block = doc.findBlockByNumber(target_idx)
        if block.isValid():
            start = block.position()
            end = start + len(block.text())
            self._jump_to_range(start, end)
            self.statusBar().showMessage(
                f"Zur vermuteten Typst-Fehlerstelle gesprungen (Zeile {target_idx + 1}).",
                5000,
            )

    def open_resource_downloader(self, initial_category: str = "dicts"):
        from ui.resource_downloader_dialog import ResourceDownloaderDialog

        dlg = ResourceDownloaderDialog(
            self.settings,
            initial_category=initial_category,
            theme=self.theme,
            parent=self,
        )
        dlg.exec()
        self.settings = AppSettings.load()
        if "dicts" in dlg.downloaded_categories:
            sc = getattr(self.editor, "spellchecker", None)
            if sc is not None and hasattr(sc, "reload_dictionaries"):
                sc.reload_dictionaries()
            self.editor.highlighter.rehighlight()
        if dlg.downloaded_files:
            self.statusBar().showMessage(
                f"Ressourcen geladen: {len(dlg.downloaded_files)} Datei(en)",
                4000,
            )

    def open_app_settings(self):
        dlg = SettingsDialog(self.settings, parent=self)
        if dlg.exec():
            self.settings = AppSettings.load()
            sc = getattr(self.editor, "spellchecker", None)
            if sc is not None:
                if hasattr(sc, "reload_dictionaries"):
                    sc.reload_dictionaries()
                if hasattr(sc, "set_language_map"):
                    sc.set_language_map(self.settings.language_dicts)
            self.editor.highlighter.rehighlight()
            self.project_settings.set_available_languages(list(self.settings.language_dicts.keys()))
            proj_root = getattr(self.project, "root_dir", self.project.root) if self.project else None
            self.project_settings.load_from_project(proj_root, self.settings.to_dict())
            if hasattr(self.tools_panel, "set_language_tags"):
                self.tools_panel.set_language_tags(list(self.settings.language_dicts.keys()))
            self._apply_page_profile(self.project_settings.current_values())
            self._apply_effective_theme()
            self._rebuild_recent_menus()

    def open_plugin_manager(self):
        dlg = PluginManagerDialog(
            self.plugin_manager.plugins,
            self,
            pinned_ids=self.settings.pinned_plugins,
        )
        if dlg.exec():
            self.settings.disabled_plugins = dlg.disabled_plugin_ids()
            self.settings.pinned_plugins = dlg.pinned_plugin_ids()
            self.settings.save()
            self.plugin_manager.load_all(self.settings.disabled_plugins)
            self.plugin_manager.populate_menu(
                self._plugins_menu,
                on_manage=self.open_plugin_manager,
                pinned_ids=self.settings.pinned_plugins,
            )
            self.editor.refresh_ruler_caps()
            self.refresh_themes()
            self.statusBar().showMessage("Plugin-Einstellungen übernommen.", 3000)

    def open_search_dialog(self, project_mode: bool = False):
        if self.search_dialog is None:
            self.search_dialog = SearchReplaceDialog(
                editor=self.editor,
                get_project_fn=lambda: self.project,
                save_current_fn=lambda: self.save_current(create_snapshot=False)
                if self._is_dirty and self.current_doc
                else None,
                parent=self,
                regex_store=self.regex_store,
            )
            self.search_dialog.jumpRequested.connect(self._jump_to_match)
            self.search_dialog.projectReplaced.connect(self._reload_after_project_replace)

        selected = self.editor.textCursor().selectedText().replace("\u2029", " ").strip()
        self.search_dialog.open_tab(project_mode=project_mode, prefill=selected)

    def _jump_to_match(self, path: Path, start: int, length: int):
        if self.current_doc is None or self.current_doc.path != path:
            self.load_document(path)
        self._jump_to_range(start, start + length)

    def _reload_after_project_replace(self):
        if self.current_doc is not None:
            self.load_document(self.current_doc.path)
        if self.project:
            self.project_tree.refresh_tree()

    def open_glyph_picker(self):
        self.glyph_picker.popup_centered_on(self.editor)

    def _insert_glyph(self, glyph: str):
        self.editor.textCursor().insertText(glyph)
        self.editor.setFocus()

    def open_table_dialog(self):
        cursor = self.editor.textCursor()
        full_text = self.editor.toPlainText()
        found = find_djot_table_at_cursor(full_text, cursor.position())

        initial_data = found[2] if found is not None else None
        dlg = TableEditorDialog(initial_data=initial_data, parent=self)
        if not dlg.exec():
            return

        djot_table = dlg.get_djot()
        if not djot_table.strip():
            return

        cursor.beginEditBlock()
        if found is not None:
            start_pos, end_pos, _ = found
            cursor.setPosition(start_pos)
            cursor.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(djot_table)
        else:
            prefix = "" if (cursor.position() == 0 or full_text[:cursor.position()].endswith("\n\n")) else "\n\n"
            cursor.insertText(f"{prefix}{djot_table}\n")
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def apply_language_tag(self):
        lang = ""
        if hasattr(self.tools_panel, "lang_tag_combo"):
            lang = self.tools_panel.lang_tag_combo.currentText().strip()
        if not lang:
            lang, ok = QInputDialog.getText(self, "Sprach-Tag", "Sprachkürzel (z. B. en, fr, la):", text="la")
            if not ok or not lang.strip():
                return
            lang = lang.strip()
        self.editor.wrap_selection("[", f"]{{lang={lang}}}")

    def open_syntax_help(self):
        SyntaxHelpDialog(self).exec()

    def open_about_dialog(self):
        AboutDialog(self).exec()

    def get_core_commands(self) -> list[PaletteCommand]:
        return [
            PaletteCommand("Neue Datei erstellen", "Strg+N", self.new_file, "neu datei dokument leer"),
            PaletteCommand("Datei öffnen…", "Strg+O", self.open_single_file, "oeffnen datei djot"),
            PaletteCommand("Datei speichern", "Strg+S", lambda: self.save_current(True), "save"),
            PaletteCommand("Speichern unter…", "Strg+Umschalt+S", self.save_as, "save as speichern unter"),
            PaletteCommand("Projektdatei (.djpr) öffnen…", "", self.open_project_file, "projekt djpr oeffnen"),
            PaletteCommand("Projektdatei (.djpr) erzeugen", "", self.create_project_manifest, "projekt djpr manifest erzeugen"),
            PaletteCommand("Projekt als ZIP exportieren…", "", self.export_project_as_zip, "projekt zip export sichern teilen"),
            PaletteCommand("Projekt aus ZIP importieren…", "", self.import_project_from_zip, "projekt zip import entpacken"),
            PaletteCommand("Projekt schließen", "", self.close_project, "projekt schliessen close"),
            PaletteCommand("Projektlexikon / Glossar öffnen", "Strg+Umschalt+L", self.open_lexicon_tab, "lexikon glossar figuren orte begriffe"),
            PaletteCommand("Zeitschiene & Handlungsverlauf öffnen", "Strg+Alt+Z", self.open_timeline_dialog, "zeitschiene timeline verlauf synchronopse zeittafel"),
            PaletteCommand("Tabelle einfügen / bearbeiten…", "Strg+Umschalt+T", self.open_table_dialog, "tabelle grid spalten zeilen"),
            PaletteCommand("Quellensammlung & Zitat einfügen (.bib)", "", self.open_bib_dialog, "bibtex literatur quelle zitat citeproc"),
            PaletteCommand("Dokument importieren (.docx, .odt, .html, .md)", "Strg+Umschalt+I", self.open_import_dialog, "pandoc import word"),
            PaletteCommand("Fachdaten importieren (TaxoLang / Cooklang)", "", self.open_fach_import_dialog, "taxolang cooklang rezept botanik warenkunde jinja import"),
            PaletteCommand("Zwischenablage bereinigt einfügen (Djot / Reintext)", "Strg+Umschalt+V", self.editor.paste_special_dialog, "paste html clipboard"),
            PaletteCommand("Zeilen zusammenfassen", "Strg+J", self.join_editor_lines, "zeilen absatz verbinden join umbruch"),
            PaletteCommand("Blocksatz-Vorschau umschalten", "", self.toggle_justify_preview, "blocksatz ausrichtung satzansicht justify"),
            PaletteCommand("Atmosphäre-Effekte umschalten", "", self.toggle_atmosphere_effects, "atmosphaere deko textur ruhe effekte"),
            PaletteCommand("Exportieren (PDF, DIN-5008-Brief, ePub, HTML…)", "Strg+E", self.open_export_dialog, "pandoc typst druck"),
            PaletteCommand("Programmeinstellungen", "Strg+,", self.open_app_settings, "pandoc typst wörterbuch"),
            PaletteCommand("Zusatz-Ressourcen herunterladen (Wörterbücher, CSL, ICC…)", "", lambda: self.open_resource_downloader("dicts"), "download wörterbuch openthesaurus csl icc sha256"),
            PaletteCommand("Plugins verwalten…", "", self.open_plugin_manager, "plugins erweiterungen aktivieren deaktivieren"),
            PaletteCommand("Glyphen & Sonderzeichen einfügen", "Strg+G", self.open_glyph_picker, "sonderzeichen"),
            PaletteCommand("Suchen & Ersetzen", "Strg+F", lambda: self.open_search_dialog(False), "find"),
            PaletteCommand("Projektweit suchen", "Strg+Umschalt+H", lambda: self.open_search_dialog(True), "projekt"),
            PaletteCommand("Lektorat: Einfügen ({+Text+})", "Strg+Umschalt+E", lambda: self.editor.smart_toggle_inline("insert", "{+", "+}"), "lektorat"),
            PaletteCommand("Lektorat: Streichen ({-Text-})", "Strg+Umschalt+X", lambda: self.editor.smart_toggle_inline("delete", "{-", "-}"), "lektorat"),
            PaletteCommand("Block-Kapseln ein-/ausschalten", "", lambda: self.act_capsules.toggle(), "kapsel folding tabelle bild"),
            PaletteCommand("Kapsel am Cursor auf-/zuklappen", "Strg+Umschalt+K", self.editor.toggle_capsule_at_cursor, "kapsel folding quelltext"),
            PaletteCommand("Zeilenlineal umschalten", "F6", self.toggle_ruler, "mechanik"),
            PaletteCommand("Typenwerk umschalten", "F7", self.toggle_typebars, "mechanik"),
            PaletteCommand("Fokus-Modus umschalten", "F8", self.toggle_focus_mode, "focus"),
            PaletteCommand("Schreibmaschinen-Walze umschalten", "F9", self.toggle_typewriter_mode, "typewriter"),
            PaletteCommand("Projektbaum ein-/ausblenden", "F10", self.toggle_left_panel, "sidebar"),
            PaletteCommand("Rechtes Panel ein-/ausblenden", "F11", self.toggle_right_panel, "sidebar"),
            PaletteCommand("Lektorats-Tab öffnen", "F12", self.open_notes_tab, "lektorat"),
            PaletteCommand("Menüleiste ein-/ausblenden", "Strg+M", self.toggle_menubar, "menu"),
            PaletteCommand("Djot-Syntaxhilfe", "F1", self.open_syntax_help, "hilfe"),
        ]

    def open_command_palette(self):
        commands = self.get_core_commands()
        if hasattr(self, "plugin_manager"):
            for pcmd in self.plugin_manager.commands:
                commands.append(
                    PaletteCommand(
                        f"[Plugin] {pcmd.title}",
                        pcmd.shortcut,
                        pcmd.callback,
                        f"plugin {pcmd.plugin_id} {pcmd.keywords}",
                    )
                )
        self.command_palette.set_commands(commands)
        self.command_palette.popup_centered_on(self.editor)

    # ------------------------------------------------------------------
    # Ansicht, Mechanik & Themes
    # ------------------------------------------------------------------
    def toggle_ruler(self):
        self.view_panel.btn_ruler.toggle()

    def toggle_typebars(self):
        self.view_panel.btn_mech.toggle()

    def toggle_focus_mode(self):
        self.view_panel.btn_focus.toggle()

    def toggle_typewriter_mode(self):
        self.view_panel.btn_typewriter.toggle()

    def _set_left_panel_visible(self, visible: bool):
        self.left_tabs.setVisible(visible)
        self.view_panel.btn_sidebar.blockSignals(True)
        self.view_panel.btn_sidebar.setChecked(visible)
        self.view_panel.btn_sidebar.blockSignals(False)
        QTimer.singleShot(0, self.editor.sync_ruler_caps_geometry)

    def toggle_left_panel(self):
        self._set_left_panel_visible(not self.left_tabs.isVisible())

    def toggle_right_panel(self):
        self.right_tabs.setVisible(not self.right_tabs.isVisible())
        QTimer.singleShot(0, self.editor.sync_ruler_caps_geometry)

    def open_notes_tab(self):
        self.right_tabs.setVisible(True)
        self.right_tabs.setCurrentWidget(self.notes_panel)

    def toggle_menubar(self):
        self._set_menubar_visible(not self.menuBar().isVisible())

    def _set_menubar_visible(self, visible: bool, persist: bool = True):
        self.menuBar().setVisible(visible)
        self.view_panel.btn_menubar.blockSignals(True)
        self.view_panel.btn_menubar.setChecked(visible)
        self.view_panel.btn_menubar.blockSignals(False)
        if persist:
            self.settings.show_menubar = visible
            self.settings.save()

    def toggle_justify_preview(self):
        self._set_justify_preview(not self.editor.justify_preview, persist=True)

    def _set_justify_preview(self, enabled: bool, persist: bool = True):
        flag = bool(enabled)
        self.editor.set_justify_preview(flag)
        self.view_panel.chk_justify.blockSignals(True)
        self.view_panel.chk_justify.setChecked(flag)
        self.view_panel.chk_justify.blockSignals(False)
        if hasattr(self, "act_justify"):
            self.act_justify.blockSignals(True)
            self.act_justify.setChecked(flag)
            self.act_justify.blockSignals(False)
        if persist:
            self.settings.justify_preview = flag
            self.settings.save()

    def toggle_atmosphere_effects(self):
        self._set_atmosphere_effects(not self.editor.atmosphere_effects, persist=True)

    def _set_atmosphere_effects(self, enabled: bool, persist: bool = True):
        flag = bool(enabled)
        self.editor.set_atmosphere_effects(flag)
        self.view_panel.chk_atmosphere.blockSignals(True)
        self.view_panel.chk_atmosphere.setChecked(flag)
        self.view_panel.chk_atmosphere.blockSignals(False)
        if hasattr(self, "act_atmosphere"):
            self.act_atmosphere.blockSignals(True)
            self.act_atmosphere.setChecked(flag)
            self.act_atmosphere.blockSignals(False)
        is_office = (
            getattr(getattr(self, "plugin_manager", None), "app_mode", "publication").lower() == "office"
        )
        self.view_panel.update_ambience_state(
            self.theme,
            atmosphere_enabled=flag,
            office_mode=is_office,
        )
        if persist:
            self.settings.atmosphere_effects = flag
            self.settings.save()

    def _set_ambience_enabled(self, enabled: bool, persist: bool = True):
        flag = bool(enabled)
        self.editor.set_ambience_enabled(flag)
        self.view_panel.chk_ambience.blockSignals(True)
        self.view_panel.chk_ambience.setChecked(flag)
        self.view_panel.chk_ambience.blockSignals(False)
        is_office = (
            getattr(getattr(self, "plugin_manager", None), "app_mode", "publication").lower() == "office"
        )
        self.view_panel.update_ambience_state(
            self.theme,
            atmosphere_enabled=self.editor.atmosphere_effects,
            office_mode=is_office,
        )
        if persist:
            self.settings.ambience_enabled = flag
            self.settings.save()

    def _set_ambience_volume(self, value_pct: int, persist: bool = True):
        clamped = max(0, min(100, int(value_pct)))
        vol = clamped / 100.0
        self.editor.set_ambience_volume(vol)
        self.view_panel.slider_ambience_vol.blockSignals(True)
        self.view_panel.slider_ambience_vol.setValue(clamped)
        self.view_panel.slider_ambience_vol.blockSignals(False)
        if persist:
            self.settings.ambience_volume = round(vol, 2)
            self.settings.save()

    def join_editor_lines(self):
        if self.editor.join_lines():
            self.statusBar().showMessage("Zeilen zusammengefasst (Strg+Z zum Rückgängigmachen).", 2500)

    def _on_ruler_slots_changed(self, slots: dict):
        self.settings.ruler_slots = slots
        self.settings.save()

    def _register_core_ruler_actions(self):
        """Registriert die 13 Kern-Formatierungsaktionen für die runden Lineal-Endknöpfe (Spec 007)."""
        ed = self.editor
        core_actions = [
            RulerAction(
                action_id="bold",
                label="B",
                title="Fett",
                tooltip="Fett (*…*) — Strg+B",
                callback=lambda: ed.smart_toggle_inline("strong", "*", "*"),
                is_active=lambda: ed.is_inline_active("strong"),
            ),
            RulerAction(
                action_id="italic",
                label="I",
                title="Kursiv",
                tooltip="Kursiv (_…_) — Strg+I",
                callback=lambda: ed.smart_toggle_inline("emphasis", "_", "_"),
                is_active=lambda: ed.is_inline_active("emphasis"),
            ),
            RulerAction(
                action_id="heading_cycle",
                label="H",
                title="Überschrift (# → ## → ###)",
                tooltip="Überschrift-Ebene durchschalten (# → ## → ### → aus)",
                callback=ed.cycle_heading_level,
                is_active=ed.is_heading_active,
            ),
            RulerAction(
                action_id="superscript",
                label="x²",
                title="Hochgestellt",
                tooltip="Hochgestellt (^…^) — Strg+Alt+H",
                callback=lambda: ed.smart_toggle_inline("superscript", "^", "^"),
                is_active=lambda: ed.is_inline_active("superscript"),
            ),
            RulerAction(
                action_id="subscript",
                label="x₂",
                title="Tiefgestellt",
                tooltip="Tiefgestellt (~…~) — Strg+Alt+T",
                callback=lambda: ed.smart_toggle_inline("subscript", "~", "~"),
                is_active=lambda: ed.is_inline_active("subscript"),
            ),
            RulerAction(
                action_id="inline_code",
                label="<>",
                title="Inline-Code",
                tooltip="Inline-Code (`…`)",
                callback=lambda: ed.smart_toggle_inline("verbatim", "`", "`"),
                is_active=lambda: ed.is_inline_active("verbatim"),
            ),
            RulerAction(
                action_id="highlight",
                label="=",
                title="Textmarker",
                tooltip="Textmarker ({=…=}) — Strg+Umschalt+M",
                callback=lambda: ed.smart_toggle_inline("mark", "{=", "=}"),
                is_active=lambda: ed.is_inline_active("mark"),
            ),
            RulerAction(
                action_id="blockquote",
                label="»",
                title="Zitat",
                tooltip="Blockzitat (>) ein-/ausschalten",
                callback=ed.toggle_blockquote,
                is_active=ed.is_blockquote_active,
            ),
            RulerAction(
                action_id="scene_break",
                label="—",
                title="Szenentrenner",
                tooltip="Szenenwechsel-Linie (---) einfügen",
                callback=ed.insert_scene_break,
            ),
            RulerAction(
                action_id="footnote",
                label="¹",
                title="Fußnote",
                tooltip="Fußnote ([^n]) einfügen — Strg+Umschalt+F",
                callback=ed.insert_footnote,
            ),
            RulerAction(
                action_id="editorial_note",
                label="%",
                title="Lektorats-Notiz",
                tooltip="Lektorats-Notiz ({% … %}) — Strg+Umschalt+N",
                callback=lambda: ed.wrap_selection("{% ", " %}"),
            ),
            RulerAction(
                action_id="glyph_picker",
                label="Ω",
                title="Glyphen-Picker",
                tooltip="Glyphen & Sonderzeichen… (Strg+G)",
                callback=self.open_glyph_picker,
            ),
            RulerAction(
                action_id="table",
                label="⊞",
                title="Tabelle",
                tooltip="Tabelle einfügen / bearbeiten… (Strg+Umschalt+T)",
                callback=self.open_table_dialog,
            ),
        ]
        for act in core_actions:
            ed.register_core_ruler_action(act)

    def _is_path_in_project(self, path: Path | None) -> bool:
        """Prüft, ob eine geöffnete Datei innerhalb des aktuellen Projektordners liegt."""
        if self.project is None or path is None:
            return False
        try:
            proj_root = getattr(self.project, "root_dir", self.project.root).resolve()
            return path.resolve().is_relative_to(proj_root)
        except OSError:
            return False

    def _is_project_theme_active(self) -> bool:
        """True, wenn ein Projekt mit gültigem Projekt-Theme für die aktuelle Ansicht aktiv ist."""
        if self.project is None:
            return False
        proj_key = (getattr(self.project, "theme", "") or "").strip()
        if not proj_key or proj_key not in self.themes:
            return False
        if self.current_doc is not None and not self._is_path_in_project(self.current_doc.path):
            return False
        return True

    def _effective_theme_key(self) -> str:
        """Bestimmt das effektive Theme: Projekt-Theme (falls aktiv) > globales Theme."""
        if self._is_project_theme_active() and self.project is not None:
            return self.project.theme.strip()
        return self.settings.theme

    def _apply_effective_theme(self):
        """Wendet das effektive Theme an, ohne das globale Standard-Theme zu überschreiben."""
        desired_key = self._effective_theme_key()
        target = self.themes.get(desired_key) or self.themes.get("papier") or BUILTIN_THEMES["papier"]
        if self.theme.key != target.key:
            self.apply_theme(target)
        self._populate_theme_combo()

    def refresh_themes(self, reload_disk: bool = True):
        """Lädt Kern-, Benutzer- und Plugin-Themes neu und aktualisiert die Auswahl."""
        merged = load_all_themes() if reload_disk else dict(self.themes)
        if hasattr(self, "plugin_manager"):
            merged.update(self.plugin_manager.plugin_themes)
        self.themes = merged

        if hasattr(self, "project_settings"):
            self.project_settings.set_available_themes(self.themes)
        self._apply_effective_theme()

    def _on_theme_combo_changed(self):
        key = str(self.view_panel.theme_combo.currentData() or "papier")
        theme = self.themes.get(key, BUILTIN_THEMES["papier"])
        self.apply_theme(theme)
        if self._is_project_theme_active():
            self.statusBar().showMessage(
                f"Theme temporär auf „{theme.name}“ umgestellt (Projekt-Theme bleibt in den Projekt-Einstellungen).",
                3500,
            )
            return
        self.settings.theme = key
        self.settings.theme_user_selected = True
        self.settings.save()

    def apply_theme(self, theme: Theme):
        self.theme = theme
        prev_loading = self._loading_doc
        self._loading_doc = True
        try:
            self.editor.apply_theme(theme)
        finally:
            self._loading_doc = prev_loading
        if hasattr(self.project_tree, "apply_theme"):
            self.project_tree.apply_theme(theme)
        self.lexicon_panel.apply_theme(theme)
        self.project_settings.apply_theme(theme)
        self.tools_panel.apply_theme(theme)
        self.notes_panel.apply_theme(theme)
        self.view_panel.apply_theme(theme)
        is_office = (
            getattr(getattr(self, "plugin_manager", None), "app_mode", "publication").lower() == "office"
        )
        self.view_panel.update_ambience_state(
            theme,
            atmosphere_enabled=self.editor.atmosphere_effects,
            office_mode=is_office,
        )

        app_qss = f"""
            QMainWindow, QDialog, QMessageBox, QInputDialog {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QDialog QScrollArea, QDialog QScrollArea > QWidget > QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border: none;
            }}
            QMainWindow {{
                background-color: {theme.desk_bg};
            }}
            QDialog QLabel, QDialog QCheckBox, QDialog QRadioButton, QGroupBox {{
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 8px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 4px;
                color: {theme.comment_fg};
            }}
            QDialog QPushButton, QMessageBox QPushButton {{
                background-color: {theme.button_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 12px;
            }}
            QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            QDialog QPushButton:default, QMessageBox QPushButton:default {{
                background-color: {theme.button_checked};
                font-weight: bold;
            }}
            QDialog QLineEdit, QDialog QSpinBox, QDialog QDoubleSpinBox,
            QDialog QComboBox, QPlainTextEdit, QDialog QTextEdit,
            QDialog QTextBrowser, QDialog QListWidget, QDialog QTreeWidget,
            QDialog QTableWidget {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                selection-background-color: {theme.button_checked};
                selection-color: {theme.toolbar_fg};
            }}
            QCheckBox::indicator {{
                width: 14px;
                height: 14px;
                border: 1px solid {theme.toolbar_border};
                border-radius: 3px;
                background-color: {theme.input_bg};
            }}
            QCheckBox::indicator:hover {{
                border: 1px solid {theme.ribbon_accent};
            }}
            QCheckBox::indicator:checked {{
                background-color: {theme.ribbon_accent};
                border: 1px solid {theme.ribbon_accent};
            }}
            QCheckBox::indicator:disabled {{
                background-color: {theme.desk_bg};
                border: 1px solid {theme.toolbar_border};
            }}
            QHeaderView::section {{
                background-color: {theme.desk_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                padding: 4px 6px;
            }}
            QTableCornerButton::section {{
                background-color: {theme.desk_bg};
                border: 1px solid {theme.toolbar_border};
            }}
            QMenuBar {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border-bottom: 1px solid {theme.toolbar_border};
            }}
            QMenuBar::item:selected {{
                background-color: {theme.button_hover};
            }}
            QMenu {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
            }}
            QMenu::item:selected {{
                background-color: {theme.button_checked};
                color: {theme.toolbar_fg};
            }}
            QMenu::separator {{
                height: 1px;
                background: {theme.toolbar_border};
                margin: 4px 6px;
            }}
            QSplitter::handle {{
                background-color: {theme.toolbar_border};
                width: 1px;
            }}
            QTabWidget::pane {{
                background-color: {theme.toolbar_bg};
                border: 1px solid {theme.toolbar_border};
            }}
            QTabBar {{
                background-color: {theme.desk_bg};
            }}
            QTabBar::tab {{
                background-color: {theme.desk_bg};
                color: {theme.comment_fg};
                border: 1px solid {theme.toolbar_border};
                border-bottom: none;
                padding: 5px 10px;
                margin-right: 1px;
            }}
            QTabBar::tab:selected {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                font-weight: bold;
            }}
            QTabBar::tab:hover:!selected {{
                background-color: {theme.button_hover};
            }}
            QComboBox QAbstractItemView {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                selection-background-color: {theme.button_checked};
                selection-color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
            }}
            QStatusBar {{
                background-color: {theme.toolbar_bg};
                color: {theme.comment_fg};
                border-top: 1px solid {theme.toolbar_border};
            }}
            QStatusBar QLabel {{
                color: {theme.comment_fg};
            }}
            QToolTip {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
            }}
        """
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(app_qss)
        else:
            self.setStyleSheet(app_qss)

        if hasattr(self, "plugin_manager"):
            self.plugin_manager.emit("on_theme_changed", theme)

    def closeEvent(self, event):
        self.autosave_timer.stop()
        self._text_debounce_timer.stop()
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.run_unload_hooks()
        if self._is_dirty and self.current_doc is not None:
            self.save_current(create_snapshot=True)
        if hasattr(self.editor, "sound") and hasattr(self.editor.sound, "stop"):
            self.editor.sound.stop()

        app = QApplication.instance()
        if app is not None:
            for widget in list(app.topLevelWidgets()):
                if widget is not self and widget.isVisible():
                    widget.close()

        super().closeEvent(event)
        if event.isAccepted() and app is not None:
            app.quit()
