import inspect

from PySide6.QtWidgets import QMessageBox

from qfluentwidgets import (
    FluentWindow,
    FluentIcon,
    NavigationItemPosition
)

from core.database import DatabaseManager
from core.browser_manager import BrowserManager
from core.config_manager import ConfigManager
from core.logger import Logger
from core.task_controller import TaskController

from gui.pages.dashboard_page import DashboardPage
from gui.pages.report_page import ReportPage
from gui.pages.download_page import DownloadPage
from gui.pages.signer_page import SignerPage
from gui.pages.upload_page import UploadPage
from gui.pages.queue_page import QueuePage
from gui.pages.logs_page import LogsPage
from gui.pages.settings_page import SettingsPage


class MainWindow(FluentWindow):

    def __init__(self):
        super().__init__()

        self._closing = False

        # Shared application services
        self.database = DatabaseManager()
        self.config = ConfigManager()
        self.logger = Logger()

        # Legacy/shared browser remains available until DownloadPage and
        # UploadPage are migrated to the dedicated automation thread.
        self.browser = BrowserManager(
            logger=self.logger
        )

        # One background automation controller for the whole application.
        self.task_controller = TaskController(
            parent=self
        )

        self._connect_task_controller()

        self.init_window()
        self.init_pages()

    # =====================================================
    # Window
    # =====================================================

    def init_window(self):
        self.resize(1600, 900)
        self.setMinimumSize(1400, 800)

        self.setWindowTitle(
            "Character Verification Automation Suite (CVAS v2)"
        )

    # =====================================================
    # Shared controller signals
    # =====================================================

    def _connect_task_controller(self):
        self.task_controller.task_started.connect(
            self._on_task_started
        )

        self.task_controller.task_finished.connect(
            self._on_task_finished
        )

        self.task_controller.task_failed.connect(
            self._on_task_failed
        )

        self.task_controller.task_stopped.connect(
            self._on_task_stopped
        )

        self.task_controller.message.connect(
            self._on_task_message
        )

    def _log_info(self, message):
        try:
            if hasattr(self.logger, "info"):
                self.logger.info(str(message))
            elif hasattr(self.logger, "log"):
                self.logger.log(str(message))
        except Exception:
            pass

    def _log_error(self, message):
        try:
            if hasattr(self.logger, "error"):
                self.logger.error(str(message))
            elif hasattr(self.logger, "log"):
                self.logger.log(str(message))
        except Exception:
            pass

    def _on_task_started(self, task_id, name):
        self._log_info(
            f"Background task started: {name} [{task_id}]"
        )

    def _on_task_finished(self, task_id, name, result):
        self._log_info(
            f"Background task completed: {name} [{task_id}]"
        )

        self._refresh_live_pages()

    def _on_task_failed(self, task_id, name, error):
        self._log_error(
            f"Background task failed: {name} [{task_id}]\n{error}"
        )

        self._refresh_live_pages()

    def _on_task_stopped(self, task_id, name):
        self._log_info(
            f"Background task stopped: {name} [{task_id}]"
        )

        self._refresh_live_pages()

    def _on_task_message(self, message):
        self._log_info(message)

    def _refresh_live_pages(self):
        """
        Refresh pages after an automation task changes database state.
        Missing refresh methods are ignored for compatibility.
        """

        for page_name in (
            "dashboardPage",
            "queuePage",
            "downloadPage",
            "uploadPage",
            "reportPage"
        ):
            page = getattr(
                self,
                page_name,
                None
            )

            if page is None:
                continue

            for method_name in (
                "refresh_dashboard",
                "refresh_data",
                "refresh_batches",
                "refresh_table",
                "load_data"
            ):
                method = getattr(
                    page,
                    method_name,
                    None
                )

                if callable(method):
                    try:
                        method()
                    except Exception:
                        pass

                    break

    # =====================================================
    # Page construction
    # =====================================================

    def _create_page(
        self,
        page_class,
        **available_dependencies
    ):
        """
        Creates a page using only constructor parameters supported by
        that page.

        This keeps the application compatible with the current pages,
        while automatically injecting task_controller into upgraded
        DownloadPage/UploadPage versions later.
        """

        try:
            signature = inspect.signature(
                page_class.__init__
            )

            parameters = signature.parameters

            accepts_kwargs = any(
                parameter.kind
                == inspect.Parameter.VAR_KEYWORD
                for parameter in parameters.values()
            )

            if accepts_kwargs:
                kwargs = available_dependencies
            else:
                kwargs = {
                    name: value
                    for name, value
                    in available_dependencies.items()
                    if name in parameters
                }

            return page_class(
                **kwargs
            )

        except Exception:
            # Preserve a useful traceback rather than silently creating
            # a page with missing dependencies.
            raise

    def init_pages(self):
        shared_dependencies = {
            "database": self.database,
            "browser_manager": self.browser,
            "config_manager": self.config,
            "logger": self.logger,
            "task_controller": self.task_controller
        }

        self.dashboardPage = self._create_page(
            DashboardPage,
            **shared_dependencies
        )

        self.reportPage = self._create_page(
            ReportPage,
            **shared_dependencies
        )

        self.downloadPage = self._create_page(
            DownloadPage,
            **shared_dependencies
        )

        self.signerPage = self._create_page(
            SignerPage,
            **shared_dependencies
        )

        self.uploadPage = self._create_page(
            UploadPage,
            **shared_dependencies
        )

        self.queuePage = self._create_page(
            QueuePage,
            **shared_dependencies
        )

        self.logsPage = self._create_page(
            LogsPage,
            **shared_dependencies
        )

        self.settingsPage = self._create_page(
            SettingsPage,
            **shared_dependencies
        )

        self.addSubInterface(
            self.dashboardPage,
            FluentIcon.HOME,
            "Dashboard"
        )

        self.addSubInterface(
            self.reportPage,
            FluentIcon.DOCUMENT,
            "Report Automation"
        )

        self.addSubInterface(
            self.downloadPage,
            FluentIcon.DOWN,
            "Bulk Download"
        )

        self.addSubInterface(
            self.signerPage,
            FluentIcon.EDIT,
            "Digital Sign"
        )

        self.addSubInterface(
            self.uploadPage,
            FluentIcon.UP,
            "Bulk Upload"
        )

        self.addSubInterface(
            self.queuePage,
            FluentIcon.SYNC,
            "Queue Manager"
        )

        self.addSubInterface(
            self.logsPage,
            FluentIcon.HISTORY,
            "Logs"
        )

        self.addSubInterface(
            self.settingsPage,
            FluentIcon.SETTING,
            "Settings",
            NavigationItemPosition.BOTTOM
        )

        self.navigationInterface.setCurrentItem(
            self.dashboardPage.objectName()
        )

    # =====================================================
    # Running process state
    # =====================================================

    def _page_process_running(
        self,
        page_name
    ):
        page = getattr(
            self,
            page_name,
            None
        )

        if page is None:
            return False

        method = getattr(
            page,
            "is_process_running",
            None
        )

        if not callable(method):
            return False

        try:
            return bool(
                method()
            )
        except Exception:
            return False

    def has_running_process(self):
        controller_running = bool(
            self.task_controller
            and self.task_controller.is_busy
        )

        legacy_download_running = (
            self._page_process_running(
                "downloadPage"
            )
        )

        legacy_upload_running = (
            self._page_process_running(
                "uploadPage"
            )
        )

        return (
            controller_running
            or legacy_download_running
            or legacy_upload_running
        )

    def request_all_processes_stop(self):
        if (
            self.task_controller
            and self.task_controller.is_busy
        ):
            self.task_controller.stop_current_task()

        for page_name in (
            "downloadPage",
            "uploadPage"
        ):
            page = getattr(
                self,
                page_name,
                None
            )

            if page is None:
                continue

            running_method = getattr(
                page,
                "is_process_running",
                None
            )

            stop_method = getattr(
                page,
                "request_stop",
                None
            )

            try:
                is_running = (
                    callable(running_method)
                    and running_method()
                )
            except Exception:
                is_running = False

            if (
                is_running
                and callable(stop_method)
            ):
                try:
                    stop_method()
                except Exception:
                    pass

    # =====================================================
    # Shutdown
    # =====================================================

    def _shutdown_services(self):
        # The controller must be stopped before browser/database cleanup.
        try:
            if self.task_controller:
                self.task_controller.shutdown(
                    wait_ms=5000
                )
        except Exception as exc:
            self._log_error(
                f"Task controller shutdown error: {exc}"
            )

        try:
            if self.browser:
                self.browser.close()
        except Exception as exc:
            self._log_error(
                f"Browser close error: {exc}"
            )

        try:
            if self.database:
                self.database.close()
        except Exception as exc:
            self._log_error(
                f"Database close error: {exc}"
            )

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return

        if self.has_running_process():
            answer = QMessageBox.question(
                self,
                "Process Running",
                (
                    "Download/Upload process अभी चल रहा है.\n\n"
                    "Stop request भेजकर application बंद करनी है?"
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if answer != QMessageBox.Yes:
                event.ignore()
                return

            self.request_all_processes_stop()

        self._closing = True
        self._shutdown_services()

        event.accept()