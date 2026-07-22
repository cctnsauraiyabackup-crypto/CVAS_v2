from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView
)

from qfluentwidgets import (
    TitleLabel,
    PushButton
)


class QueuePage(QWidget):

    def __init__(self, database=None, logger=None):
        super().__init__()

        self.database = database
        self.logger = logger

        self.setObjectName("queue")

        self.build_ui()

        self.load_queue()

    # ===================================================

    def build_ui(self):

        layout = QVBoxLayout(self)

        layout.addWidget(
            TitleLabel("Queue Manager")
        )

        button_layout = QHBoxLayout()

        self.refreshButton = PushButton("Refresh")

        self.refreshButton.clicked.connect(
            self.load_queue
        )

        button_layout.addWidget(self.refreshButton)

        button_layout.addStretch()

        layout.addLayout(button_layout)

        self.table = QTableWidget()

        self.table.setColumnCount(8)

        self.table.setHorizontalHeaderLabels([
            "ID",
            "Batch",
            "Certificate No",
            "Download",
            "Sign",
            "Upload",
            "Retry",
            "Remarks"
        ])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )

        layout.addWidget(self.table)

    # ===================================================

    def load_queue(self):

        if self.database is None:
            return

        jobs = self.database.execute("""
            SELECT
                jobs.id,
                batches.batch_name,
                jobs.certificate_no,
                jobs.download_status,
                jobs.sign_status,
                jobs.upload_status,
                jobs.retry_count,
                COALESCE(jobs.remarks,'')
            FROM jobs
            LEFT JOIN batches
            ON batches.id=jobs.batch_id
            ORDER BY jobs.id
        """).fetchall()

        self.table.setRowCount(len(jobs))

        for row, job in enumerate(jobs):

            for col, value in enumerate(job):

                item = QTableWidgetItem(str(value))

                self.table.setItem(
                    row,
                    col,
                    item
                )

        if self.logger:
            self.logger.info(
                f"Queue Loaded : {len(jobs)} records"
            )

    # ===================================================

    def refresh(self):

        self.load_queue()