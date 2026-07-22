from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QVBoxLayout
)

from PySide6.QtCore import Qt

from qfluentwidgets import (
    CaptionLabel,
    StrongBodyLabel
)


class StatisticsItem(QFrame):

    def __init__(self, title, value=0, color="#0078D4"):
        super().__init__()

        self.title = CaptionLabel(title)
        self.value = StrongBodyLabel(str(value))
        self.color = color

        self.build_ui()

    def build_ui(self):

        self.setObjectName("statisticsItem")

        self.setMinimumHeight(120)

        self.setStyleSheet("""
        #statisticsItem{
            background:white;
            border:1px solid #E6E6E6;
            border-radius:10px;
        }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15,15,15,15)

        self.title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title)

        self.value.setAlignment(Qt.AlignCenter)

        self.value.setStyleSheet(f"""
            font-size:30px;
            font-weight:700;
            color:{self.color};
        """)

        layout.addWidget(self.value)

        layout.addStretch()

    def set_value(self, value):
        self.value.setText(str(value))


# ======================================================


class StatisticsPanel(QFrame):

    def __init__(self):
        super().__init__()

        self.setObjectName("statisticsPanel")

        self.build_ui()

    def build_ui(self):

        grid = QGridLayout(self)

        grid.setContentsMargins(0,0,0,0)

        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(20)

        self.total = StatisticsItem(
            "Total Certificates",
            0,
            "#0066CC"
        )

        self.pending = StatisticsItem(
            "Pending",
            0,
            "#FF9800"
        )

        self.downloaded = StatisticsItem(
            "Downloaded",
            0,
            "#00A854"
        )

        self.signed = StatisticsItem(
            "Signed",
            0,
            "#795548"
        )

        self.uploaded = StatisticsItem(
            "Uploaded",
            0,
            "#00897B"
        )

        self.failed = StatisticsItem(
            "Failed",
            0,
            "#E53935"
        )

        self.retry = StatisticsItem(
            "Retry",
            0,
            "#8E24AA"
        )

        self.completed = StatisticsItem(
            "Completed %",
            "0%",
            "#2E7D32"
        )

        grid.addWidget(self.total,0,0)
        grid.addWidget(self.pending,0,1)
        grid.addWidget(self.downloaded,0,2)
        grid.addWidget(self.signed,0,3)

        grid.addWidget(self.uploaded,1,0)
        grid.addWidget(self.failed,1,1)
        grid.addWidget(self.retry,1,2)
        grid.addWidget(self.completed,1,3)

    # ==================================================

    def update_dashboard(self, stats):

        total = stats.get("total_jobs",0)

        pending = stats.get("pending",0)

        downloaded = stats.get("downloaded",0)

        signed = stats.get("signed",0)

        uploaded = stats.get("uploaded",0)

        failed = stats.get("failed",0)

        retry = stats.get("retry",0)

        if total:
            percent = round(uploaded*100/total,1)
        else:
            percent = 0

        self.total.set_value(total)
        self.pending.set_value(pending)
        self.downloaded.set_value(downloaded)
        self.signed.set_value(signed)
        self.uploaded.set_value(uploaded)
        self.failed.set_value(failed)
        self.retry.set_value(retry)
        self.completed.set_value(f"{percent}%")