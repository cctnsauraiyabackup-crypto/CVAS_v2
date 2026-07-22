from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QVBoxLayout,
    QWidget
)

from PySide6.QtCore import Qt

from qfluentwidgets import (
    CaptionLabel,
    StrongBodyLabel
)


class StatusItem(QFrame):

    def __init__(self, title, status="Waiting", color="#808080"):
        super().__init__()

        self.title = CaptionLabel(title)
        self.status = StrongBodyLabel(status)
        self.dot = QLabel("●")

        self.build_ui()

        self.set_status(status, color)

    # -----------------------------------------------------

    def build_ui(self):

        self.setObjectName("statusItem")

        self.setMinimumHeight(120)

        self.setStyleSheet("""

        #statusItem{

            background:white;

            border:1px solid #E6E6E6;

            border-radius:10px;

        }

        """)

        layout = QVBoxLayout(self)

        layout.setContentsMargins(15,15,15,15)

        layout.setSpacing(10)

        layout.addWidget(
            self.title,
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        self.dot.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.dot.setStyleSheet("""
            font-size:18px;
            border:none;
        """)

        layout.addWidget(self.dot)

        self.status.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        layout.addWidget(self.status)

        layout.addStretch()

    # -----------------------------------------------------

    def set_status(self, text, color):

        self.status.setText(text)

        self.dot.setStyleSheet(f"""
            color:{color};
            font-size:18px;
            border:none;
        """)


# =========================================================


class StatusPanel(QFrame):

    def __init__(self):
        super().__init__()

        self.setObjectName("statusPanel")

        self.build_ui()

    # -----------------------------------------------------

    def build_ui(self):

        self.setStyleSheet("""

        #statusPanel{

            background:transparent;

            border:none;

        }

        """)

        grid = QGridLayout(self)

        grid.setContentsMargins(0,0,0,0)

        grid.setHorizontalSpacing(20)

        grid.setVerticalSpacing(20)

        self.browser = StatusItem(
            "Browser",
            "Waiting",
            "#808080"
        )

        self.vpn = StatusItem(
            "VPN",
            "Disconnected",
            "#E74C3C"
        )

        self.database = StatusItem(
            "Database",
            "Connected",
            "#2ECC71"
        )

        self.java = StatusItem(
            "Java Sign",
            "Ready",
            "#2ECC71"
        )

        grid.addWidget(self.browser,0,0)

        grid.addWidget(self.vpn,0,1)

        grid.addWidget(self.database,0,2)

        grid.addWidget(self.java,0,3)

    # -----------------------------------------------------

    def set_browser(self, text, color):

        self.browser.set_status(text, color)

    def set_vpn(self, text, color):

        self.vpn.set_status(text, color)

    def set_database(self, text, color):

        self.database.set_status(text, color)

    def set_java(self, text, color):

        self.java.set_status(text, color)