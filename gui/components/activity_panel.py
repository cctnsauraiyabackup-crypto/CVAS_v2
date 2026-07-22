from datetime import datetime

from PySide6.QtWidgets import (
    QFrame,
    QVBoxLayout
)

from qfluentwidgets import (
    CaptionLabel,
    PlainTextEdit
)


class ActivityPanel(QFrame):

    def __init__(self):
        super().__init__()

        self.setObjectName("activityPanel")

        self.build_ui()

        self.log("CVAS Started")
        self.log("Waiting for user...")

    # -----------------------------------------------------

    def build_ui(self):

        self.setStyleSheet("""

        #activityPanel{

            background:white;

            border:1px solid #E6E6E6;

            border-radius:10px;

        }

        """)

        layout = QVBoxLayout(self)

        layout.setContentsMargins(20,20,20,20)

        layout.setSpacing(12)

        # --------------------------------------------

        self.title = CaptionLabel(
            "Live Activity"
        )

        layout.addWidget(self.title)

        # --------------------------------------------

        self.console = PlainTextEdit()

        self.console.setReadOnly(True)

        self.console.setMinimumHeight(260)

        layout.addWidget(self.console)

    # =====================================================

    def log(self, message):

        time = datetime.now().strftime("%H:%M:%S")

        self.console.appendPlainText(
            f"[{time}] {message}"
        )

    # =====================================================

    def info(self, message):

        self.log(f"INFO    : {message}")

    # =====================================================

    def success(self, message):

        self.log(f"SUCCESS : {message}")

    # =====================================================

    def warning(self, message):

        self.log(f"WARNING : {message}")

    # =====================================================

    def error(self, message):

        self.log(f"ERROR   : {message}")

    # =====================================================

    def clear(self):

        self.console.clear()

    # =====================================================

    def demo(self):

        self.clear()

        self.info("Browser Started")

        self.success("Login Successful")

        self.info("Downloading Reports")

        self.success("10 Reports Downloaded")

        self.warning("VPN Disconnected")

        self.error("Upload Failed")