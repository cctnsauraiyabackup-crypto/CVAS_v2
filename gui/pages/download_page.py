from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QApplication
)

from qfluentwidgets import (
    TitleLabel,
    BodyLabel,
    PrimaryPushButton,
    PushButton,
    ComboBox,
    TextEdit,
    ProgressBar,
    InfoBar,
    InfoBarPosition
)

from core.download_manager import DownloadManager
from core.vpn_download_manager import VPNDownloadManager


class DownloadPage(QWidget):

    def __init__(
        self,
        database=None,
        browser_manager=None,
        config_manager=None,
        logger=None
    ):
        super().__init__()

        self.setObjectName("download")

        self.database = database
        self.browser_manager = browser_manager
        self.config_manager = config_manager
        self.logger = logger

        self.active_manager = None
        self.active_process = None
        self.process_running = False
        self.stop_requested = False

        self.build_ui()
        self.load_batches()

    # =====================================================
    # UI
    # =====================================================

    def build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(15)

        main_layout.addWidget(
            TitleLabel("Bulk Download")
        )

        self.process_status = BodyLabel(
            "Status: Ready"
        )
        main_layout.addWidget(
            self.process_status
        )

        self.batch_combo = ComboBox()
        self.batch_combo.setPlaceholderText(
            "Select Internet Batch"
        )
        main_layout.addWidget(
            self.batch_combo
        )

        button_layout = QHBoxLayout()

        self.refresh_btn = PrimaryPushButton(
            "Refresh Batches"
        )
        self.start_btn = PrimaryPushButton(
            "Start Internet Download"
        )
        self.open_vpn_btn = PrimaryPushButton(
            "Open VPN CCTNS"
        )
        self.vpn_start_btn = PrimaryPushButton(
            "Start VPN Download"
        )
        self.stop_btn = PushButton(
            "Stop Download"
        )
        self.stop_btn.setEnabled(False)

        self.refresh_btn.clicked.connect(
            self.load_batches
        )
        self.start_btn.clicked.connect(
            self.start_download
        )
        self.open_vpn_btn.clicked.connect(
            self.open_vpn_portal
        )
        self.vpn_start_btn.clicked.connect(
            self.start_vpn_download
        )
        self.stop_btn.clicked.connect(
            self.request_stop
        )

        button_layout.addWidget(
            self.refresh_btn
        )
        button_layout.addWidget(
            self.start_btn
        )
        button_layout.addWidget(
            self.open_vpn_btn
        )
        button_layout.addWidget(
            self.vpn_start_btn
        )
        button_layout.addWidget(
            self.stop_btn
        )

        main_layout.addLayout(
            button_layout
        )

        self.progress = ProgressBar()
        self.progress.setValue(0)
        main_layout.addWidget(
            self.progress
        )

        main_layout.addWidget(
            BodyLabel("Download Log")
        )

        self.log_box = TextEdit()
        self.log_box.setReadOnly(True)
        main_layout.addWidget(
            self.log_box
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
            title="Error",
            content=message,
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=6000,
            parent=self
        )

    def show_success(self, message):
        message = str(message)

        InfoBar.success(
            title="Success",
            content=message,
            orient=InfoBarPosition.TOP_RIGHT,
            isClosable=True,
            duration=4500,
            parent=self
        )

    # =====================================================
    # Running state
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
            self.active_process = process_name or "Download"
            self.stop_requested = False
            self.process_status.setText(
                f"Status: {self.active_process} running"
            )
        else:
            self.active_process = None
            self.active_manager = None
            self.process_status.setText(
                "Status: Ready"
            )

        self.refresh_btn.setEnabled(
            not running
        )
        self.start_btn.setEnabled(
            not running
        )
        self.open_vpn_btn.setEnabled(
            not running
        )
        self.vpn_start_btn.setEnabled(
            not running
        )
        self.batch_combo.setEnabled(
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

        if self.active_manager is not None:
            stop_method = getattr(
                self.active_manager,
                "stop",
                None
            )

            if callable(stop_method):
                try:
                    stop_method()
                except Exception as error:
                    self.log(
                        f"Stop request error: {error}"
                    )

        self.log(
            "Stop requested. Current certificate/request complete होने के बाद process रुकेगा।"
        )

    # =====================================================
    # Batch handling
    # =====================================================

    def load_batches(self):
        self.batch_combo.clear()

        if not self.database:
            return

        try:
            batches = self.database.get_all_batches(
                as_dict=True
            )

            for batch in batches:
                batch_id = batch.get("id", "")
                batch_name = batch.get("batch_name", "")
                total_records = batch.get(
                    "total_records",
                    0
                )

                display_text = (
                    f"{batch_id} - {batch_name} | "
                    f"Total: {total_records}"
                )

                self.batch_combo.addItem(
                    display_text,
                    userData=batch_id
                )

        except Exception as error:
            self.show_error(
                f"Unable to load batches: {error}"
            )

    def selected_batch_id(self):
        current_index = (
            self.batch_combo.currentIndex()
        )

        if current_index < 0:
            return None

        return self.batch_combo.itemData(
            current_index
        )

    # =====================================================
    # Progress
    # =====================================================

    def update_progress(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = 0

        value = max(
            0,
            min(100, value)
        )

        self.progress.setValue(value)
        QApplication.processEvents()

    # =====================================================
    # Internet download
    # =====================================================

    def start_download(self):
        if self.process_running:
            self.show_error(
                "A download process is already running."
            )
            return

        batch_id = self.selected_batch_id()

        if not batch_id:
            self.show_error(
                "Please select an Internet batch first."
            )
            return

        if not self.browser_manager:
            self.show_error(
                "Browser Manager not available."
            )
            return

        page = self.browser_manager.get_page()

        if page is None:
            self.show_error(
                "Browser not started. Start browser and login to the Internet portal first."
            )
            return

        self.progress.setValue(0)
        self.set_running_state(
            True,
            "Internet Download"
        )
        self.log(
            "Internet download started..."
        )

        try:
            manager = DownloadManager(
                database=self.database,
                browser_manager=self.browser_manager,
                config_manager=self.config_manager,
                logger=self.logger
            )
            self.active_manager = manager

            result = manager.download_pending_jobs(
                batch_id=batch_id,
                progress_callback=self.update_progress,
                message_callback=self.log,
                error_callback=self.log
            )

            message = (
                "Internet download stopped."
                if self.stop_requested
                else (
                    "Internet download completed. "
                    f"Total: {result.get('total', 0)}, "
                    f"Downloaded: {result.get('downloaded', 0)}, "
                    f"Failed: {result.get('failed', 0)}"
                )
            )

            self.log(message)

            if not self.stop_requested:
                self.show_success(message)

        except Exception as error:
            if self.stop_requested:
                self.log(
                    f"Internet download stopped: {error}"
                )
            else:
                self.show_error(
                    f"Internet Download Error: {error}"
                )

                if self.logger:
                    self.logger.error(
                        f"Internet Download Error: {error}"
                    )

        finally:
            self.set_running_state(False)
            self.load_batches()

    # =====================================================
    # VPN portal
    # =====================================================

    def open_vpn_portal(self):
        if self.process_running:
            self.show_error(
                "Download process running है। पहले उसे stop करें।"
            )
            return

        if not self.browser_manager:
            self.show_error(
                "Browser Manager not available."
            )
            return

        self.log(
            "Opening VPN CCTNS Portal..."
        )

        try:
            result = (
                self.browser_manager
                .start_vpn_portal()
            )

            self.log(
                f"start_vpn_portal returned: {result}"
            )

            last_error = getattr(
                self.browser_manager,
                "last_error",
                ""
            )

            if last_error:
                self.log(
                    f"Browser Manager Error: {last_error}"
                )

            page = self.browser_manager.get_page()

            if (
                page is not None
                and "10.135.55.21"
                in (page.url or "")
            ):
                self.show_success(
                    "VPN CCTNS portal opened."
                )
                return

            if result:
                self.show_success(
                    "VPN CCTNS portal opened. Complete login in the same Chrome window."
                )
                return

            self.show_error(
                "Unable to open VPN portal."
            )

        except Exception as error:
            self.show_error(
                f"VPN Portal Error: {error}"
            )

    # =====================================================
    # VPN login detection
    # =====================================================

    def get_logged_in_cctns_page(self):
        if not self.browser_manager:
            return None

        method = getattr(
            self.browser_manager,
            "get_cctns_page",
            None
        )

        if callable(method):
            try:
                return method()
            except Exception:
                return None

        return None

    def get_open_browser_urls(self):
        if not self.browser_manager:
            return []

        method = getattr(
            self.browser_manager,
            "get_all_page_urls",
            None
        )

        if callable(method):
            try:
                return method()
            except Exception:
                return []

        return []

    # =====================================================
    # VPN download
    # =====================================================

    def start_vpn_download(self):
        if self.process_running:
            self.show_error(
                "A download process is already running."
            )
            return

        self.log(
            "Start VPN Download button clicked..."
        )
        QApplication.processEvents()

        if not self.browser_manager:
            self.show_error(
                "Browser Manager not available."
            )
            return

        page = self.get_logged_in_cctns_page()

        if page is None:
            self.log(
                "CCTNS login अभी detect नहीं हुआ। Login complete होने की प्रतीक्षा की जा रही है..."
            )

            wait_method = getattr(
                self.browser_manager,
                "wait_for_cctns_login",
                None
            )

            if callable(wait_method):
                page = wait_method(
                    timeout_seconds=180,
                    status_callback=self.log
                )

        if page is None:
            open_urls = self.get_open_browser_urls()

            open_tabs_text = (
                " | ".join(open_urls)
                if open_urls
                else "No controlled browser tab found"
            )

            self.show_error(
                "CCTNS login 3 मिनट तक detect नहीं हुआ। "
                f"Open tabs: {open_tabs_text}"
            )
            return

        self.progress.setValue(0)
        self.set_running_state(
            True,
            "VPN Download"
        )
        self.log(
            "VPN pending certificate download started..."
        )

        try:
            manager = VPNDownloadManager(
                database=self.database,
                browser_manager=self.browser_manager,
                config_manager=self.config_manager,
                logger=self.logger
            )
            self.active_manager = manager

            result = manager.download_pending_list(
                progress_callback=self.update_progress,
                message_callback=self.log,
                error_callback=self.log
            )

            message = (
                "VPN download stopped."
                if self.stop_requested
                else (
                    "VPN download completed. "
                    f"Batch: {result.get('batch_id', 0)}, "
                    f"Total: {result.get('total', 0)}, "
                    f"Downloaded: {result.get('downloaded', 0)}, "
                    f"Skipped: {result.get('skipped', 0)}, "
                    f"Failed: {result.get('failed', 0)}"
                )
            )

            self.log(message)

            if not self.stop_requested:
                self.show_success(message)

        except Exception as error:
            if self.stop_requested:
                self.log(
                    f"VPN download stopped: {error}"
                )
            else:
                self.show_error(
                    f"VPN Download Error: {error}"
                )

                if self.logger:
                    self.logger.error(
                        f"VPN Download Error: {error}"
                    )

        finally:
            self.set_running_state(False)
            self.load_batches()

    # =====================================================
    # Widget lifecycle
    # =====================================================

    def closeEvent(self, event):
        if self.process_running:
            self.request_stop()

        super().closeEvent(event)