"""Application entry point for CounselReach Desktop."""

from __future__ import annotations

import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from counselreach import APP_ID, APP_NAME, APP_VERSION
from counselreach.config import get_logs_dir, get_resource_path
from counselreach.core.database import init_database
from counselreach.ui.main_window import MainWindow
from counselreach.ui.theme import apply_theme


def _configure_logging() -> None:
    log_file = get_logs_dir() / "counselreach.log"
    handler = RotatingFileHandler(str(log_file), maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _install_exception_hook() -> None:
    logger = logging.getLogger("counselreach.crash")

    def _handle(exc_type, exc_val, exc_tb) -> None:
        tb_str = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
        logger.critical("Unhandled exception:\n%s", tb_str)
        if QApplication.instance():
            QMessageBox.critical(
                None,
                f"{APP_NAME} — Unexpected Error",
                f"An unexpected error occurred and has been logged.\n\n{exc_val}",
            )

    sys.excepthook = _handle


def main() -> int:
    _configure_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting %s v%s", APP_NAME, APP_VERSION)

    # Proper Windows taskbar icon grouping
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    # HiDPI smooth scaling across 100%, 125%, 150%, 200% Windows display scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    apply_theme(app)

    icon_path = get_resource_path("assets", "counselreach.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    _install_exception_hook()

    try:
        init_database()
    except Exception as exc:
        logger.exception("Database initialization failed")
        QMessageBox.critical(None, f"{APP_NAME} — Database Error", f"Could not initialize local database:\n\n{exc}")
        return 1

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
