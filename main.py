import sys
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.i18n import init_i18n
from core.settings import AppSettings
from core.themes import BUILTIN_THEMES, load_all_themes
from ui.splash import TypewriterSplash

__version__ = "4.4.0.0"

def _extract_startup_file(args: list[str]) -> Path | None:
    """Liest einen per Doppelklick oder Kommandozeile übergebenen Dateipfad aus."""
    for arg in args:
        if not arg or arg.startswith("-"):
            continue
        candidate = Path(arg).expanduser()
        if candidate.is_file():
            return candidate.resolve()
    return None


def main():
    app = QApplication(sys.argv)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")

    icon_path = Path(__file__).resolve().parent / "assets" / "app.ico"
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        icon_path = Path(sys.executable).resolve().parent / "assets" / "app.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # 1. Einstellungen & aktives Theme laden, damit das Poster direkt passt
    settings = AppSettings.load()
    themes = load_all_themes()
    theme_key = getattr(settings, "theme", getattr(settings, "theme_key", "papier"))
    active_theme = themes.get(theme_key, BUILTIN_THEMES["papier"])

    splash = TypewriterSplash(theme=active_theme, version="4.4.0.0")
    splash.show()
    splash.set_status("Lade Sprache & Einstellungen…", 0.12)

    init_i18n(settings.ui_language)

    splash.set_status("Lade Hauptfenster…", 0.22)
    from ui.main_window import MainWindow

    window = MainWindow(
        on_status=splash.set_status,
        settings=settings,
        themes=themes,
    )

    # 2. Optional: Übergebene .dj-Datei (z. B. per Doppelklick im Explorer) direkt öffnen
    startup_file = _extract_startup_file(app.arguments()[1:])
    if startup_file is not None and startup_file.suffix.lower() == ".dj":
        splash.set_status(f"Öffne {startup_file.name}…", 0.92)
        window.load_document(startup_file)

    splash.set_status("Bereit.", 1.0)
    window.show()
    splash.finish_gracefully(window, min_ms=750)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
