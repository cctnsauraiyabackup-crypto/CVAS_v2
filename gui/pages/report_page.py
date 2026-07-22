from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFileDialog,
    QFrame
)

from qfluentwidgets import (
    TitleLabel,
    BodyLabel,
    StrongBodyLabel,
    PrimaryPushButton,
    PushButton,
    LineEdit,
    TextEdit,
    InfoBar,
    InfoBarPosition
)

from pathlib import Path

from core.excel_manager import ExcelManager


class ReportPage(QWidget):

    def __init__(self, database=None, logger=None):
        super().__init__()

        self.database = database
        self.logger = logger

        self.excel_file = ""
        self.validation_result = None

        self.excel_manager = ExcelManager(
            database=self.database,
            logger=self.logger
        )

        self.setObjectName("report")

        self.build_ui()

    def build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(15)

        title = TitleLabel("Report Automation")
        root.addWidget(title)

        top = QHBoxLayout()

        self.fileBox = LineEdit()
        self.fileBox.setPlaceholderText("Select Excel / CSV Report...")

        self.browseButton = PushButton("Browse")
        self.browseButton.clicked.connect(self.select_excel)

        top.addWidget(self.fileBox)
        top.addWidget(self.browseButton)

        root.addLayout(top)

        self.batchName = LineEdit()
        self.batchName.setPlaceholderText("Batch Name")
        root.addWidget(self.batchName)

        statFrame = QFrame()
        statLayout = QHBoxLayout(statFrame)

        self.totalLabel = StrongBodyLabel("0")
        self.validLabel = StrongBodyLabel("0")
        self.invalidLabel = StrongBodyLabel("0")
        self.duplicateLabel = StrongBodyLabel("0")
        self.readyLabel = StrongBodyLabel("0")

        statLayout.addWidget(BodyLabel("Total"))
        statLayout.addWidget(self.totalLabel)

        statLayout.addSpacing(20)

        statLayout.addWidget(BodyLabel("Valid"))
        statLayout.addWidget(self.validLabel)

        statLayout.addSpacing(20)

        statLayout.addWidget(BodyLabel("Invalid"))
        statLayout.addWidget(self.invalidLabel)

        statLayout.addSpacing(20)

        statLayout.addWidget(BodyLabel("Duplicate"))
        statLayout.addWidget(self.duplicateLabel)

        statLayout.addSpacing(20)

        statLayout.addWidget(BodyLabel("Ready"))
        statLayout.addWidget(self.readyLabel)

        root.addWidget(statFrame)

        self.preview = TextEdit()
        self.preview.setReadOnly(True)
        root.addWidget(self.preview)

        bottom = QHBoxLayout()

        self.validateButton = PushButton("Validate")
        self.createBatchButton = PrimaryPushButton("Create Batch + Queue")
        self.clearButton = PushButton("Clear")

        self.createBatchButton.setEnabled(False)

        self.validateButton.clicked.connect(self.validate_excel)
        self.createBatchButton.clicked.connect(self.create_batch)
        self.clearButton.clicked.connect(self.clear_all)

        bottom.addWidget(self.validateButton)
        bottom.addWidget(self.createBatchButton)
        bottom.addWidget(self.clearButton)

        root.addLayout(bottom)

    def select_excel(self):
        file, _ = QFileDialog.getOpenFileName(
            self,
            "Select Excel / CSV",
            "",
            "Excel / CSV (*.xlsx *.xlsm *.csv)"
        )

        if not file:
            return

        self.excel_file = file
        self.validation_result = None

        self.fileBox.setText(file)

        if not self.batchName.text().strip():
            self.batchName.setText(Path(file).stem)

        self.preview.setPlainText(
            f"Selected File:\n{file}\n\nClick Validate to check records."
        )

        self.createBatchButton.setEnabled(False)
        self.reset_counts()

    def validate_excel(self):
        if not self.excel_file:
            self.error("Please select Excel / CSV first.")
            return

        try:
            self.preview.setPlainText("Reading file...")

            records = self.excel_manager.read_file(self.excel_file)

            self.validation_result = self.excel_manager.validate_records(records)

            self.update_counts(self.validation_result)

            self.preview.setPlainText(
                self.excel_manager.preview_text(self.validation_result)
            )

            if self.validation_result["ready"] > 0:
                self.createBatchButton.setEnabled(True)
                self.success(
                    f"{self.validation_result['ready']} records ready for queue."
                )
            else:
                self.createBatchButton.setEnabled(False)
                self.error("No valid certificate found for queue.")

        except Exception as e:
            self.createBatchButton.setEnabled(False)
            self.error(str(e))
            self.preview.setPlainText(f"Validation Error:\n{e}")

            if self.logger:
                self.logger.error(str(e))

    def create_batch(self):
        if not self.database:
            self.error("Database not available.")
            return

        if not self.validation_result:
            self.error("Please validate Excel first.")
            return

        valid_records = self.validation_result.get("valid_records", [])

        if not valid_records:
            self.error("No valid records to import.")
            return

        batch_name = self.batchName.text().strip()

        if not batch_name:
            batch_name = Path(self.excel_file).stem

        try:
            batch_id = self.database.create_batch(
                batch_name=batch_name,
                total_records=len(valid_records)
            )

            result = self.database.add_jobs(
                batch_id=batch_id,
                certificate_list=valid_records
            )

            self.preview.append("")
            self.preview.append("Database Import Completed")
            self.preview.append("-" * 40)
            self.preview.append(f"Batch ID : {batch_id}")
            self.preview.append(f"Inserted : {result.get('inserted', 0)}")
            self.preview.append(f"Skipped : {result.get('skipped', 0)}")

            self.success(
                f"Batch {batch_id} created. Inserted {result.get('inserted', 0)} records."
            )

            self.createBatchButton.setEnabled(False)

        except Exception as e:
            self.error(str(e))

            if self.logger:
                self.logger.error(str(e))

    def update_counts(self, result):
        self.totalLabel.setText(str(result.get("total", 0)))
        self.validLabel.setText(str(result.get("valid", 0)))
        self.invalidLabel.setText(str(result.get("invalid", 0)))
        self.duplicateLabel.setText(str(result.get("duplicate", 0)))
        self.readyLabel.setText(str(result.get("ready", 0)))

    def reset_counts(self):
        self.totalLabel.setText("0")
        self.validLabel.setText("0")
        self.invalidLabel.setText("0")
        self.duplicateLabel.setText("0")
        self.readyLabel.setText("0")

    def clear_all(self):
        self.excel_file = ""
        self.validation_result = None

        self.fileBox.clear()
        self.batchName.clear()
        self.preview.clear()

        self.reset_counts()
        self.createBatchButton.setEnabled(False)

    def success(self, message):
        InfoBar.success(
            title="Success",
            content=str(message),
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=3500,
            parent=self
        )

    def error(self, message):
        InfoBar.error(
            title="Error",
            content=str(message),
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=4500,
            parent=self
        )