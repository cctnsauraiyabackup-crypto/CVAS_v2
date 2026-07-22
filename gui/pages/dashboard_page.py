from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QSizePolicy
)

from qfluentwidgets import ScrollArea

from automation.login import LoginAutomation
from core.browser_manager import BrowserManager
from gui.components.activity_panel import ActivityPanel
from gui.components.progress_panel import ProgressPanel
from gui.components.statistics_panel import StatisticsPanel
from gui.components.status_panel import StatusPanel
from gui.components.toolbar import ToolBar


class DashboardPage(ScrollArea):

    def __init__(
        self,
        database=None,
        browser_manager=None,
        logger=None
    ):
        super().__init__()

        self.setObjectName(
            "dashboard"
        )

        self.database = database
        self.logger = logger

        if browser_manager is not None:
            self.browser = browser_manager

        else:
            self.browser = BrowserManager(
                logger=self.logger
            )

        self.init_ui()
        self.connect_signals()

        # App start पर पहली बार dashboard load
        self.refresh_dashboard(
            show_activity=True
        )

        # Dashboard database से हर 3 सेकंड में refresh होगा
        self.refresh_timer = QTimer(
            self
        )

        self.refresh_timer.timeout.connect(
            self.auto_refresh_dashboard
        )

        self.refresh_timer.start(
            3000
        )

    # =====================================================
    # UI
    # =====================================================

    def init_ui(self):
        container = QWidget()

        self.setWidget(
            container
        )

        self.setWidgetResizable(
            True
        )

        container.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Expanding
        )

        layout = QVBoxLayout(
            container
        )

        layout.setContentsMargins(
            30,
            30,
            30,
            30
        )

        layout.setSpacing(
            20
        )

        self.toolbar = ToolBar()

        layout.addWidget(
            self.toolbar
        )

        self.statusPanel = StatusPanel()

        layout.addWidget(
            self.statusPanel
        )

        self.statisticsPanel = StatisticsPanel()

        layout.addWidget(
            self.statisticsPanel
        )

        self.progressPanel = ProgressPanel()

        layout.addWidget(
            self.progressPanel
        )

        self.activityPanel = ActivityPanel()

        layout.addWidget(
            self.activityPanel
        )

        layout.addStretch()

    # =====================================================
    # Signals
    # =====================================================

    def connect_signals(self):
        self.toolbar.startBrowserClicked.connect(
            self.start_browser
        )

        self.toolbar.stopBrowserClicked.connect(
            self.stop_browser
        )

        self.toolbar.refreshClicked.connect(
            self.manual_refresh_dashboard
        )

        self.toolbar.loginClicked.connect(
            self.login
        )

    # =====================================================
    # Dashboard refresh
    # =====================================================

    def manual_refresh_dashboard(self):
        """
        Toolbar Refresh button से manual refresh।
        Activity log में message दिखेगा।
        """

        self.refresh_dashboard(
            show_activity=True
        )

    def auto_refresh_dashboard(self):
        """
        Timer द्वारा background refresh।
        Activity panel में हर 3 सेकंड message नहीं जोड़ेगा।
        """

        self.refresh_dashboard(
            show_activity=False
        )

    def refresh_dashboard(
        self,
        show_activity=False
    ):
        try:
            stats = self.get_dashboard_stats()

            self.statisticsPanel.update_dashboard(
                stats
            )

            self.update_browser_status()

            if show_activity:
                total_jobs = int(
                    stats.get(
                        "total_jobs",
                        0
                    )
                    or 0
                )

                failed = int(
                    stats.get(
                        "failed",
                        0
                    )
                    or 0
                )

                uploaded = int(
                    stats.get(
                        "uploaded",
                        0
                    )
                    or 0
                )

                self.activityPanel.info(
                    "Dashboard refreshed. "
                    f"Total Certificates: {total_jobs}, "
                    f"Uploaded: {uploaded}, "
                    f"Failed: {failed}"
                )

        except Exception as error:
            if show_activity:
                self.activityPanel.error(
                    f"Dashboard refresh error: {error}"
                )

            if self.logger:
                self.logger.error(
                    f"Dashboard refresh error: {error}"
                )

    def get_dashboard_stats(self):
        """
        पहले DatabaseManager का existing get_dashboard_stats()
        उपयोग करता है।

        उसके result में fields missing हों तो direct SQL से
        reliable values लेकर merge करता है।
        """

        stats = {}

        if self.database is None:
            return self.empty_stats()

        # Existing DatabaseManager method
        existing_method = getattr(
            self.database,
            "get_dashboard_stats",
            None
        )

        if callable(existing_method):
            try:
                result = existing_method()

                if result:
                    stats.update(
                        dict(result)
                    )

            except Exception as error:
                if self.logger:
                    self.logger.warning(
                        "Database get_dashboard_stats failed: "
                        f"{error}"
                    )

        # Reliable direct count query
        row = self.database.execute(
            """
            SELECT
                COUNT(*) AS total_jobs,

                SUM(
                    CASE
                        WHEN download_status = 'Pending'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending,

                SUM(
                    CASE
                        WHEN download_status = 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS downloaded,

                SUM(
                    CASE
                        WHEN sign_status = 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS signed,

                SUM(
                    CASE
                        WHEN upload_status = 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS uploaded,

                SUM(
                    CASE
                        WHEN download_status = 'Failed'
                          OR sign_status = 'Failed'
                          OR upload_status = 'Failed'
                        THEN 1
                        ELSE 0
                    END
                ) AS failed,

                SUM(
                    CASE
                        WHEN download_status = 'Completed'
                         AND sign_status != 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending_sign,

                SUM(
                    CASE
                        WHEN sign_status = 'Completed'
                         AND upload_status != 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending_upload

            FROM jobs
            """
        ).fetchone()

        if row is not None:
            try:
                database_stats = dict(
                    row
                )

            except Exception:
                database_stats = {
                    "total_jobs": row[0],
                    "pending": row[1],
                    "downloaded": row[2],
                    "signed": row[3],
                    "uploaded": row[4],
                    "failed": row[5],
                    "pending_sign": row[6],
                    "pending_upload": row[7]
                }

            for key, value in database_stats.items():
                stats[key] = int(
                    value or 0
                )

        # StatisticsPanel के लिए expected aliases
        stats["total"] = int(
            stats.get(
                "total_jobs",
                stats.get(
                    "total",
                    0
                )
            )
            or 0
        )

        stats["total_jobs"] = int(
            stats.get(
                "total_jobs",
                stats.get(
                    "total",
                    0
                )
            )
            or 0
        )

        stats["pending"] = int(
            stats.get(
                "pending",
                0
            )
            or 0
        )

        stats["downloaded"] = int(
            stats.get(
                "downloaded",
                0
            )
            or 0
        )

        stats["signed"] = int(
            stats.get(
                "signed",
                0
            )
            or 0
        )

        stats["uploaded"] = int(
            stats.get(
                "uploaded",
                0
            )
            or 0
        )

        stats["failed"] = int(
            stats.get(
                "failed",
                0
            )
            or 0
        )

        stats["pending_sign"] = int(
            stats.get(
                "pending_sign",
                0
            )
            or 0
        )

        stats["pending_upload"] = int(
            stats.get(
                "pending_upload",
                0
            )
            or 0
        )

        return stats

    @staticmethod
    def empty_stats():
        return {
            "total": 0,
            "total_jobs": 0,
            "pending": 0,
            "downloaded": 0,
            "signed": 0,
            "uploaded": 0,
            "failed": 0,
            "pending_sign": 0,
            "pending_upload": 0
        }

    # =====================================================
    # Browser status
    # =====================================================

    def update_browser_status(self):
        if (
            self.browser
            and getattr(
                self.browser,
                "is_running",
                False
            )
        ):
            self.statusPanel.set_browser(
                "Running",
                "#2ECC71"
            )

        else:
            self.statusPanel.set_browser(
                "Stopped",
                "#808080"
            )

    # =====================================================
    # Browser actions
    # =====================================================

    def start_browser(self):
        if not self.browser:
            self.activityPanel.error(
                "Browser Manager not available."
            )
            return

        self.activityPanel.info(
            "Starting Internet Portal..."
        )

        try:
            success = (
                self.browser
                .start_internet_portal()
            )

            if success:
                self.statusPanel.set_browser(
                    "Running",
                    "#2ECC71"
                )

                self.activityPanel.success(
                    "Internet Certificate Portal Opened."
                )

            else:
                self.statusPanel.set_browser(
                    "Failed",
                    "#E74C3C"
                )

                last_error = getattr(
                    self.browser,
                    "last_error",
                    ""
                )

                if last_error:
                    self.activityPanel.error(
                        "Unable to open Internet Portal. "
                        f"{last_error}"
                    )

                else:
                    self.activityPanel.error(
                        "Unable to open Internet Portal."
                    )

        except Exception as error:
            self.statusPanel.set_browser(
                "Failed",
                "#E74C3C"
            )

            self.activityPanel.error(
                f"Browser Start Error: {error}"
            )

            if self.logger:
                self.logger.error(
                    f"Browser Start Error: {error}"
                )

    def stop_browser(self):
        if not self.browser:
            self.activityPanel.error(
                "Browser Manager not available."
            )
            return

        try:
            self.browser.close()

            self.statusPanel.set_browser(
                "Stopped",
                "#808080"
            )

            self.activityPanel.info(
                "Browser Closed."
            )

        except Exception as error:
            self.activityPanel.error(
                f"Browser close error: {error}"
            )

            if self.logger:
                self.logger.error(
                    f"Browser close error: {error}"
                )

    def refresh_browser(self):
        if not self.browser:
            self.activityPanel.error(
                "Browser Manager not available."
            )
            return

        try:
            success = self.browser.refresh()

            if success:
                self.activityPanel.info(
                    "Browser Refreshed."
                )

            else:
                self.activityPanel.error(
                    "Browser refresh failed."
                )

        except Exception as error:
            self.activityPanel.error(
                f"Browser refresh error: {error}"
            )

    # =====================================================
    # Login
    # =====================================================

    def login(self):
        if not self.browser:
            self.activityPanel.error(
                "Browser Manager not available."
            )
            return

        try:
            login_bot = LoginAutomation(
                browser_manager=self.browser,
                logger=self.logger
            )

            self.activityPanel.info(
                "Opening TS Portal login page..."
            )

            login_bot.ensure_login()

            self.activityPanel.success(
                "Login successful / detected."
            )

            self.statusPanel.set_browser(
                "Logged In",
                "#2ECC71"
            )

        except Exception as error:
            self.activityPanel.error(
                str(error)
            )

            if self.logger:
                self.logger.error(
                    f"Login error: {error}"
                )

    # =====================================================
    # External module updates
    # =====================================================

    def update_statistics(
        self,
        pending,
        downloaded,
        signed,
        uploaded
    ):
        """
        अन्य pages/components से manual statistics update support।
        """

        stats = {
            "pending": int(
                pending or 0
            ),
            "downloaded": int(
                downloaded or 0
            ),
            "signed": int(
                signed or 0
            ),
            "uploaded": int(
                uploaded or 0
            )
        }

        self.statisticsPanel.update_dashboard(
            stats
        )

    def update_progress(
        self,
        value,
        task,
        filename,
        eta
    ):
        self.progressPanel.update_progress(
            value,
            task,
            filename,
            eta
        )

    def add_log(
        self,
        message
    ):
        self.activityPanel.info(
            str(message)
        )

    # =====================================================
    # Widget lifecycle
    # =====================================================

    def showEvent(
        self,
        event
    ):
        """
        Dashboard tab दिखाई देते ही तत्काल refresh।
        """

        super().showEvent(
            event
        )

        self.refresh_dashboard(
            show_activity=False
        )

    def closeEvent(
        self,
        event
    ):
        if hasattr(
            self,
            "refresh_timer"
        ):
            self.refresh_timer.stop()

        super().closeEvent(
            event
        )