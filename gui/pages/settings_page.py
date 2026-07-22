from PySide6.QtWidgets import QWidget, QVBoxLayout
from qfluentwidgets import TitleLabel


class SettingsPage(QWidget):

    def __init__(self):
        super().__init__()

        self.setObjectName("settings")

        layout = QVBoxLayout(self)

        layout.addWidget(
            TitleLabel("Settings")
        )