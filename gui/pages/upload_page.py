from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QApplication
)

from qfluentwidgets import (
    TitleLabel,
    BodyLabel,
    StrongBodyLabel,
    PrimaryPushButton,
    PushButton,
    TextEdit,
    ProgressBar,
    InfoBar,
    InfoBarPosition
)

from core.upload_manager import UploadManager


class UploadPage(QWidget):

    def __init__(
        self,
        database=None,
        browser_manager=None,
        config_manager=None,
        logger=None
    ):
        super().__init__()

        self.setObjectName("upload")

        self.database = database
        self.browser_manager = browser_manager
        self.config_manager = config_manager
        self.logger = logger

        self.manager = None
        self.process_running = False
        self.active_process = None
        self.stop_requested = False

        if (
            self.database is not None
            and self.browser_manager is not None
            and self.config_manager is not None
        ):
            self.manager = UploadManager(
                database=self.database,
                browser_manager=self.browser_manager,
                config_manager=self.config_manager,
                logger=self.logger
            )

        self.build_ui()

    # =====================================================
    # UI
    # =====================================================

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        layout.addWidget(
            TitleLabel(
                "Bulk Upload"
            )
        )

        self.process_status = BodyLabel(
            "Status: Ready"
        )
        layout.addWidget(
            self.process_status
        )

        layout.addWidget(
            BodyLabel(
                "Dry Test certificate/detail/file matching verify करता है। "
                "Bulk Upload वास्तविक signed PDFs upload करता है।"
            )
        )

        stats_row = QHBoxLayout()

        self.total_value = StrongBodyLabel("0")
        self.verified_value = StrongBodyLabel("0")
        self.failed_value = StrongBodyLabel("0")
        self.not_found_value = StrongBodyLabel("0")

        stats_row.addWidget(BodyLabel("Total:"))
        stats_row.addWidget(self.total_value)
        stats_row.addSpacing(20)
        stats_row.addWidget(BodyLabel("Verified:"))
        stats_row.addWidget(self.verified_value)
        stats_row.addSpacing(20)
        stats_row.addWidget(BodyLabel("Failed:"))
        stats_row.addWidget(self.failed_value)
        stats_row.addSpacing(20)
        stats_row.addWidget(BodyLabel("Not Found:"))
        stats_row.addWidget(self.not_found_value)
        stats_row.addStretch()

        layout.addLayout(stats_row)

        button_row = QHBoxLayout()

        self.test_two_btn = PrimaryPushButton(
            "Dry Test - 2 Records"
        )
        self.test_all_btn = PrimaryPushButton(
            "Dry Test - All Signed PDFs"
        )
        self.single_upload_btn = PrimaryPushButton(
            "Single Upload Test"
        )
        self.bulk_upload_btn = PrimaryPushButton(
            "Start Bulk Upload"
        )
        self.stop_btn = PushButton(
            "Stop Upload/Test"
        )
        self.clear_log_btn = PushButton(
            "Clear Log"
        )

        self.stop_btn.setEnabled(False)

        button_row.addWidget(self.test_two_btn)
        button_row.addWidget(self.test_all_btn)
        button_row.addWidget(self.single_upload_btn)
        button_row.addWidget(self.bulk_upload_btn)
        button_row.addWidget(self.stop_btn)
        button_row.addWidget(self.clear_log_btn)

        layout.addLayout(button_row)

        self.progress = ProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        layout.addWidget(
            BodyLabel("Upload Log")
        )

        self.log_box = TextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)

        self.test_two_btn.clicked.connect(
            self.start_two_record_test
        )
        self.test_all_btn.clicked.connect(
            self.start_all_record_test
        )
        self.single_upload_btn.clicked.connect(
            self.start_single_upload_test
        )
        self.bulk_upload_btn.clicked.connect(
            self.start_bulk_upload
        )
        self.stop_btn.clicked.connect(
            self.request_stop
        )
        self.clear_log_btn.clicked.connect(
            self.log_box.clear
        )

    # =====================================================
    # Logging
    # =====================================================

    def log(self, message):
        message = str(message)
        self.log_box.append(message)
        QApplication.processEvents()

        if self.logger:
            self.logger.info(message)

    def show_error(self, message):
        message = str(message)
        self.log(message)

        InfoBar.error(
            title="Upload Error",
            content=message,
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=6000,
            parent=self
        )

    def show_success(self, message):
        message = str(message)

        InfoBar.success(
            title="Process Completed",
            content=message,
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=5000,
            parent=self
        )

    # =====================================================
    # Manager / validation
    # =====================================================

    def require_manager(self):
        if self.manager is None:
            self.show_error(
                "Upload Manager not available."
            )
            return False

        return True

    def validate_cctns_page(self):
        if not self.browser_manager:
            self.show_error(
                "Browser Manager not available."
            )
            return False

        page = self.browser_manager.get_cctns_page()

        if page is None:
            self.show_error(
                "Logged-in CCTNS browser page नहीं मिला। पहले VPN CCTNS में login करें।"
            )
            return False

        current_url = (page.url or "").lower()

        if (
            "reviewrecommendationbyspdocumentuploadlink.aspx"
            not in current_url
        ):
            self.show_error(
                "CCTNS pending upload list खुली नहीं है। "
                f"Current URL: {page.url}"
            )
            return False

        return True

    # =====================================================
    # Running state / Stop
    # =====================================================

    def is_process_running(self):
        return bool(self.process_running)

    def set_running_state(
        self,
        running,
        process_name=None
    ):
        self.process_running = bool(running)

        if running:
            self.active_process = process_name or "Upload"
            self.stop_requested = False
            self.process_status.setText(
                f"Status: {self.active_process} running"
            )
        else:
            self.active_process = None
            self.process_status.setText(
                "Status: Ready"
            )

        self.test_two_btn.setEnabled(
            not running
        )
        self.test_all_btn.setEnabled(
            not running
        )
        self.single_upload_btn.setEnabled(
            not running
        )
        self.bulk_upload_btn.setEnabled(
            not running
        )
        self.stop_btn.setEnabled(
            running
        )

        QApplication.processEvents()

    def request_stop(self):
        if not self.process_running:
            return

        self.stop_requested = True
        self.stop_btn.setEnabled(False)
        self.process_status.setText(
            "Status: Stop requested"
        )

        if self.manager is not None:
            try:
                self.manager.stop()
            except Exception as error:
                self.log(
                    f"Stop request error: {error}"
                )

        self.log(
            "Stop requested. Current certificate/request complete होने के बाद process रुकेगा।"
        )

    # =====================================================
    # Progress
    # =====================================================

    def update_progress(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = 0

        value = max(0, min(100, value))
        self.progress.setValue(value)
        QApplication.processEvents()

    # =====================================================
    # Dry tests
    # =====================================================

    def start_two_record_test(self):
        self.run_dry_test(max_records=2)

    def start_all_record_test(self):
        self.run_dry_test(max_records=None)

    def run_dry_test(self, max_records=None):
        if self.process_running:
            self.show_error(
                "Another upload/test process is already running."
            )
            return

        if not self.require_manager():
            return

        if not self.validate_cctns_page():
            return

        self.progress.setValue(0)
        self.reset_stats()
        self.set_running_state(
            True,
            "Dry Test"
        )

        if max_records == 2:
            self.log(
                "Dry test started for first 2 signed PDFs..."
            )
        else:
            self.log(
                "Dry test started for all signed PDFs..."
            )

        self.log(
            "Safety mode active: Upload button will NOT be clicked."
        )

        try:
            result = self.manager.run_dry_test(
                progress_callback=self.update_progress,
                message_callback=self.log,
                error_callback=self.log,
                max_records=max_records
            )

            self.apply_result_stats(result)

            summary = (
                "Dry test stopped."
                if self.stop_requested
                else (
                    "Dry test completed. "
                    f"Total: {result.get('total', 0)}, "
                    f"Verified: {result.get('verified', 0)}, "
                    f"Failed: {result.get('failed', 0)}, "
                    f"Not Found: {result.get('not_found', 0)}, "
                    "Uploaded: 0"
                )
            )

            self.log(summary)

            if not self.stop_requested:
                self.show_success(summary)

        except Exception as error:
            if self.stop_requested:
                self.log(
                    f"Dry test stopped: {error}"
                )
            else:
                self.show_error(str(error))

        finally:
            self.set_running_state(False)

    # =====================================================
    # Single / Bulk upload
    # =====================================================

    def start_single_upload_test(self):
        if self.process_running:
            self.show_error(
                "Another upload/test process is already running."
            )
            return

        if not self.require_manager():
            return

        if not self.validate_cctns_page():
            return

        self.progress.setValue(0)
        self.set_running_state(
            True,
            "Single Upload"
        )
        self.log(
            "Single real upload test started..."
        )

        try:
            result = self.manager.run_single_upload_test(
                progress_callback=self.update_progress,
                message_callback=self.log,
                error_callback=self.log
            )

            message = (
                "Single upload stopped."
                if self.stop_requested
                else (
                    "Single upload completed. "
                    f"Certificate: {result.get('certificate_no', '')}, "
                    f"Uploaded: {result.get('uploaded', 0)}, "
                    f"Message: {result.get('message', '')}"
                )
            )

            self.log(message)

            if not self.stop_requested:
                self.show_success(message)

        except Exception as error:
            if self.stop_requested:
                self.log(
                    f"Single upload stopped: {error}"
                )
            else:
                self.show_error(
                    f"Single Upload Error: {error}"
                )

        finally:
            self.set_running_state(False)

    def start_bulk_upload(self):
        if self.process_running:
            self.show_error(
                "Another upload/test process is already running."
            )
            return

        if not self.require_manager():
            return

        if not self.validate_cctns_page():
            return

        self.progress.setValue(0)
        self.set_running_state(
            True,
            "Bulk Upload"
        )
        self.log(
            "Bulk upload started..."
        )

        try:
            result = self.manager.run_bulk_upload(
                progress_callback=self.update_progress,
                message_callback=self.log,
                error_callback=self.log,
                max_retry=3
            )

            self.apply_result_stats(result)

            message = (
                "Bulk upload stopped."
                if self.stop_requested
                else (
                    "Bulk upload completed. "
                    f"Total: {result.get('total', 0)}, "
                    f"Uploaded: {result.get('uploaded', 0)}, "
                    f"Verified: {result.get('verified', 0)}, "
                    f"Failed: {result.get('failed', 0)}, "
                    f"Skipped: {result.get('skipped', 0)}"
                )
            )

            self.log(message)

            if not self.stop_requested:
                self.show_success(message)

        except Exception as error:
            if self.stop_requested:
                self.log(
                    f"Bulk upload stopped: {error}"
                )
            else:
                self.show_error(
                    f"Bulk Upload Error: {error}"
                )

        finally:
            self.set_running_state(False)

    # =====================================================
    # Stats
    # =====================================================

    def apply_result_stats(self, result):
        self.total_value.setText(
            str(result.get("total", 0))
        )
        self.verified_value.setText(
            str(result.get("verified", 0))
        )
        self.failed_value.setText(
            str(result.get("failed", 0))
        )
        self.not_found_value.setText(
            str(result.get("not_found", 0))
        )

    def reset_stats(self):
        self.total_value.setText("0")
        self.verified_value.setText("0")
        self.failed_value.setText("0")
        self.not_found_value.setText("0")

    # =====================================================
    # Widget lifecycle
    # =====================================================

    def closeEvent(self, event):
        if self.process_running:
            self.request_stop()

        super().closeEvent(event)