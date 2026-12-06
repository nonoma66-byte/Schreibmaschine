import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.i18n import init_i18n
from core.settings import AppSettings, get_user_data_dir
from core.themes import BUILTIN_THEMES, load_all_themes
from ui.splash import TypewriterSplash

__version__ = "4.4.0.0"


def _setup_error_logging() -> logging.Logger | None:
    """Richtet ein rotierendes error.log im Benutzerverzeichnis ein (Portable- & Nuitka-sicher)."""
    try:
        log_dir = get_user_data_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "error.log"

        logger = logging.getLogger("schreibmaschine.error")
        logger.setLevel(logging.ERROR)
        logger.propagate = False
        if not logger.handlers:
            handler = RotatingFileHandler(
                log_path,
                maxBytes=512 * 1024,
                backupCount=2,
                encoding="utf-8",
                delay=True,
            )
            handler.setFormatter(
                logging.Formatter(
                    f"%(asctime)s [%(levelname)s] (v{__version__}) %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            logger.addHandler(handler)
    except OSError:
        return None

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            if sys.stderr is not None:
                sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.error("Unbehandelte Ausnahme:", exc_info=(exc_type, exc_value, exc_tb))
        if sys.stderr is not None:
            sys.__excepthook__(exc_type, exc_value, exc_tb)

    def _handle_thread_exception(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is not None and issubclass(args.exc_type, SystemExit):
            return
        thread_name = args.thread.name if args.thread else "unbekannt"
        logger.error(
            "Unbehandelte Ausnahme in Thread '%s':",
            thread_name,
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
        if sys.stderr is not None:
            threading.__excepthook__(args)

    def _handle_qt_message(msg_type: QtMsgType, context, message: str) -> None:
        if msg_type in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            loc = f"{context.file}:{context.line}" if (context and context.file) else "Qt"
            logger.error("Qt [%s]: %s", loc, message)
        if (
            msg_type in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)
            and sys.stderr is not None
        ):
            print(message, file=sys.stderr)

    sys.excepthook = _handle_exception
    threading.excepthook = _handle_thread_exception
    qInstallMessageHandler(_handle_qt_message)
    return logger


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
    _setup_error_logging()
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
