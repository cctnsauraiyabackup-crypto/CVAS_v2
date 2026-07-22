import os
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout
)

from qfluentwidgets import (
    TitleLabel,
    BodyLabel,
    StrongBodyLabel,
    PrimaryPushButton,
    PushButton,
    TextEdit,
    InfoBar,
    InfoBarPosition
)

from core.signer_manager import SignerManager


class SignerPage(QWidget):

    def __init__(
        self,
        database=None,
        config_manager=None,
        logger=None
    ):
        super().__init__()

        self.setObjectName("signer")

        self.database = database
        self.config_manager = config_manager
        self.logger = logger

        self.manager = None

        if (
            self.database is not None
            and self.config_manager is not None
        ):
            self.manager = SignerManager(
                database=self.database,
                config_manager=(
                    self.config_manager
                ),
                logger=self.logger
            )

        self.build_ui()
        self.refresh_summary()

    # =====================================================
    # UI
    # =====================================================

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        layout.addWidget(
            TitleLabel(
                "Bulk Digital Signature"
            )
        )

        layout.addWidget(
            BodyLabel(
                "Java Bulk Sign Utility Integration"
            )
        )

        stats_row = QHBoxLayout()

        self.downloaded_value = (
            StrongBodyLabel("0")
        )

        self.signed_value = (
            StrongBodyLabel("0")
        )

        self.pending_value = (
            StrongBodyLabel("0")
        )

        stats_row.addWidget(
            BodyLabel("Downloaded:")
        )

        stats_row.addWidget(
            self.downloaded_value
        )

        stats_row.addSpacing(
            25
        )

        stats_row.addWidget(
            BodyLabel("Signed:")
        )

        stats_row.addWidget(
            self.signed_value
        )

        stats_row.addSpacing(
            25
        )

        stats_row.addWidget(
            BodyLabel("Pending Sign:")
        )

        stats_row.addWidget(
            self.pending_value
        )

        stats_row.addStretch()

        layout.addLayout(
            stats_row
        )

        button_row = QHBoxLayout()

        self.open_btn = PrimaryPushButton(
            "Open Bulk Sign Utility"
        )

        self.open_download_folder_btn = (
            PushButton(
                "Open Download Folder"
            )
        )

        self.open_signed_folder_btn = (
            PushButton(
                "Open Signed Folder"
            )
        )

        self.scan_btn = PrimaryPushButton(
            "Scan & Update Signed PDFs"
        )

        self.refresh_btn = PushButton(
            "Refresh Summary"
        )

        button_row.addWidget(
            self.open_btn
        )

        button_row.addWidget(
            self.open_download_folder_btn
        )

        button_row.addWidget(
            self.open_signed_folder_btn
        )

        button_row.addWidget(
            self.scan_btn
        )

        button_row.addWidget(
            self.refresh_btn
        )

        layout.addLayout(
            button_row
        )

        layout.addWidget(
            BodyLabel("Signer Log")
        )

        self.log_box = TextEdit()
        self.log_box.setReadOnly(True)

        layout.addWidget(
            self.log_box
        )

        self.open_btn.clicked.connect(
            self.open_bulk_signer
        )

        self.open_download_folder_btn.clicked.connect(
            self.open_download_folder
        )

        self.open_signed_folder_btn.clicked.connect(
            self.open_signed_folder
        )

        self.scan_btn.clicked.connect(
            self.scan_and_update
        )

        self.refresh_btn.clicked.connect(
            self.refresh_summary
        )

    # =====================================================
    # Helpers
    # =====================================================

    def log(self, message):
        self.log_box.append(
            str(message)
        )

        if self.logger:
            self.logger.info(
                str(message)
            )

    def show_error(self, message):
        self.log(
            message
        )

        InfoBar.error(
            title="Error",
            content=str(message),
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=5000,
            parent=self
        )

    def show_success(self, message):
        InfoBar.success(
            title="Success",
            content=str(message),
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=4000,
            parent=self
        )

    def require_manager(self):
        if self.manager is None:
            self.show_error(
                "Signer Manager not available."
            )

            return False

        return True

    # =====================================================
    # Open Java utility
    # =====================================================

    def open_bulk_signer(self):
        if not self.require_manager():
            return

        try:
            self.manager.launch_signer()

            self.log(
                "Bulk Sign Utility opened."
            )

            self.show_success(
                "Java Bulk Sign Utility opened."
            )

        except Exception as error:
            self.show_error(
                f"Unable to open signer: {error}"
            )

    # =====================================================
    # Open folders
    # =====================================================

    def open_download_folder(self):
        if not self.require_manager():
            return

        folder = self.manager.download_dir

        folder.mkdir(
            parents=True,
            exist_ok=True
        )

        try:
            os.startfile(
                str(folder.resolve())
            )

        except Exception as error:
            self.show_error(
                f"Unable to open folder: {error}"
            )

    def open_signed_folder(self):
        if not self.require_manager():
            return

        signed_folders = (
            self.manager
            .find_signed_folders()
        )

        if signed_folders:
            folder = (
                signed_folders[0]
            )

        else:
            folder = (
                self.manager
                .default_signed_dir
            )

            folder.mkdir(
                parents=True,
                exist_ok=True
            )

        try:
            os.startfile(
                str(folder.resolve())
            )

        except Exception as error:
            self.show_error(
                f"Unable to open signed folder: {error}"
            )

    # =====================================================
    # Scan and database update
    # =====================================================

    def scan_and_update(self):
        if not self.require_manager():
            return

        try:
            result = (
                self.manager
                .update_signed_status()
            )

            message = (
                "Signed PDF scan completed. "
                f"Scanned: {result['scanned']}, "
                f"Updated: {result['updated']}, "
                f"Skipped: {result['skipped']}, "
                f"Missing Jobs: "
                f"{result['missing_jobs']}, "
                f"Corrupt: {result['corrupt']}"
            )

            self.log(
                message
            )

            if result["folders"]:
                self.log(
                    "Signed folders: "
                    + " | ".join(
                        result["folders"]
                    )
                )

            self.show_success(
                message
            )

            self.refresh_summary()

        except Exception as error:
            self.show_error(
                f"Signed scan failed: {error}"
            )

    # =====================================================
    # Summary
    # =====================================================

    def refresh_summary(self):
        if self.manager is None:
            return

        try:
            summary = (
                self.manager
                .get_sign_summary()
            )

            self.downloaded_value.setText(
                str(
                    summary["downloaded"]
                )
            )

            self.signed_value.setText(
                str(
                    summary["signed"]
                )
            )

            self.pending_value.setText(
                str(
                    summary["pending_sign"]
                )
            )

        except Exception as error:
            self.log(
                f"Summary refresh failed: {error}"
            )