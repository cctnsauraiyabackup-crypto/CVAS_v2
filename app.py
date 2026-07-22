import sys
import traceback

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from qfluentwidgets import (
    setTheme,
    Theme,
)

from gui.main_window import MainWindow


def exception_hook(exc_type, exc_value, exc_tb):
    """
    Global Exception Handler
    """

    error = "".join(
        traceback.format_exception(
            exc_type,
            exc_value,
            exc_tb
        )
    )

    print(error)

    sys.__excepthook__(
        exc_type,
        exc_value,
        exc_tb
    )


def main():

    sys.excepthook = exception_hook

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)

    app.setApplicationName(
        "Character Verification Automation Suite"
    )

    app.setOrganizationName(
        "UP Police"
    )

    app.setApplicationVersion(
        "2.0"
    )

    # Fluent Theme

    setTheme(Theme.LIGHT)

    window = MainWindow()

    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()