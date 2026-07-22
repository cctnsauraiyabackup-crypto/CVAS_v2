from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QVBoxLayout
)

from qfluentwidgets import (
    CaptionLabel,
    StrongBodyLabel,
    ProgressBar
)


class ProgressPanel(QFrame):

    def __init__(self):
        super().__init__()

        self.setObjectName("progressPanel")

        self.build_ui()

    # --------------------------------------------------

    def build_ui(self):

        self.setStyleSheet("""

        #progressPanel{

            background:white;

            border:1px solid #E6E6E6;

            border-radius:10px;

        }

        """)

        layout = QVBoxLayout(self)

        layout.setContentsMargins(20,20,20,20)

        layout.setSpacing(15)

        # --------------------------------------------------

        self.title = CaptionLabel(
            "Automation Progress"
        )

        layout.addWidget(self.title)

        # --------------------------------------------------

        self.progressBar = ProgressBar()

        self.progressBar.setValue(0)

        layout.addWidget(self.progressBar)

        # --------------------------------------------------

        grid = QGridLayout()

        grid.setHorizontalSpacing(30)

        grid.setVerticalSpacing(12)

        # Percentage

        self.lblPercentTitle = CaptionLabel(
            "Progress"
        )

        self.lblPercent = StrongBodyLabel(
            "0 %"
        )

        # Current Task

        self.lblTaskTitle = CaptionLabel(
            "Current Task"
        )

        self.lblTask = StrongBodyLabel(
            "Waiting..."
        )

        # Current File

        self.lblFileTitle = CaptionLabel(
            "Current File"
        )

        self.lblFile = StrongBodyLabel(
            "-"
        )

        # ETA

        self.lblEtaTitle = CaptionLabel(
            "Estimated Time"
        )

        self.lblEta = StrongBodyLabel(
            "--:--"
        )

        # ----------------------------

        grid.addWidget(
            self.lblPercentTitle,
            0,
            0
        )

        grid.addWidget(
            self.lblPercent,
            0,
            1
        )

        grid.addWidget(
            self.lblTaskTitle,
            1,
            0
        )

        grid.addWidget(
            self.lblTask,
            1,
            1
        )

        grid.addWidget(
            self.lblFileTitle,
            2,
            0
        )

        grid.addWidget(
            self.lblFile,
            2,
            1
        )

        grid.addWidget(
            self.lblEtaTitle,
            3,
            0
        )

        grid.addWidget(
            self.lblEta,
            3,
            1
        )

        layout.addLayout(grid)

    # ==================================================

    def set_progress(self, value):

        value = max(0, min(100, int(value)))

        self.progressBar.setValue(value)

        self.lblPercent.setText(f"{value} %")

    # ==================================================

    def set_task(self, task):

        self.lblTask.setText(task)

    # ==================================================

    def set_file(self, filename):

        self.lblFile.setText(filename)

    # ==================================================

    def set_eta(self, eta):

        self.lblEta.setText(eta)

    # ==================================================

    def update_progress(
        self,
        value,
        task,
        filename,
        eta
    ):

        self.set_progress(value)

        self.set_task(task)

        self.set_file(filename)

        self.set_eta(eta)

    # ==================================================

    def reset(self):

        self.update_progress(
            0,
            "Waiting...",
            "-",
            "--:--"
        )