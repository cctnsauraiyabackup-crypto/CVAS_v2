from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout

from qfluentwidgets import (
    PrimaryPushButton,
    PushButton,
    FluentIcon
)


class ToolBar(QFrame):

    # Signals
    startBrowserClicked = Signal()
    stopBrowserClicked = Signal()
    loginClicked = Signal()
    refreshClicked = Signal()
    settingsClicked = Signal()

    def __init__(self):
        super().__init__()

        self.setObjectName("toolbar")

        self.build_ui()

    # ----------------------------------------------------

    def build_ui(self):

        self.setFixedHeight(70)

        self.setStyleSheet("""

        #toolbar{
            background:white;
            border:1px solid #E6E6E6;
            border-radius:10px;
        }

        """)

        layout = QHBoxLayout(self)

        layout.setContentsMargins(20, 12, 20, 12)

        layout.setSpacing(12)

        # ---------------- Browser ----------------

        self.btnStart = PrimaryPushButton(
            FluentIcon.PLAY,
            "Start Browser"
        )

        self.btnStop = PushButton(
            FluentIcon.CLOSE,
            "Stop"
        )

        # ---------------- Login ----------------

        self.btnLogin = PushButton(
            FluentIcon.PEOPLE,
            "Login"
        )

        # ---------------- Refresh ----------------

        self.btnRefresh = PushButton(
            FluentIcon.SYNC,
            "Refresh"
        )

        # ---------------- Settings ----------------

        self.btnSettings = PushButton(
            FluentIcon.SETTING,
            "Settings"
        )

        layout.addWidget(self.btnStart)

        layout.addWidget(self.btnStop)

        layout.addWidget(self.btnLogin)

        layout.addWidget(self.btnRefresh)

        layout.addStretch()

        layout.addWidget(self.btnSettings)

        # ---------------- Signals ----------------

        self.btnStart.clicked.connect(
            self.startBrowserClicked.emit
        )

        self.btnStop.clicked.connect(
            self.stopBrowserClicked.emit
        )

        self.btnLogin.clicked.connect(
            self.loginClicked.emit
        )

        self.btnRefresh.clicked.connect(
            self.refreshClicked.emit
        )

        self.btnSettings.clicked.connect(
            self.settingsClicked.emit
        )