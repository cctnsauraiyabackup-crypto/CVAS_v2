from PySide6.QtWidgets import QWidget, QVBoxLayout
from qfluentwidgets import TitleLabel


class LogsPage(QWidget):

    def __init__(self):
        super().__init__()

        self.setObjectName("logs")

        layout = QVBoxLayout(self)

        layout.addWidget(
            TitleLabel("Logs")
        )