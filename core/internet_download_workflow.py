from __future__ import annotations

import time
from typing import Any, Callable, Dict, Optional

from core.browser_manager import BrowserManager
from core.config_manager import ConfigManager
from core.database import DatabaseManager
from core.download_manager_v2 import DownloadManagerV2
from core.logger import Logger


class InternetDownloadWorkflow:
    """Owns the complete Internet-download browser session inside the worker thread.

    Playwright is started, used and closed in the same QThread. This avoids
    sharing Playwright Page/Browser objects created by the GUI thread.
    """

    def __init__(
        self,
        database_file: Optional[str] = None,
        logger_file: str = "logs/cvas.log",
        login_timeout_seconds: int = 300,
    ):
        self.database_file = database_file
        self.logger_file = logger_file
        self.login_timeout_seconds = int(login_timeout_seconds)

        self._stop_requested = False
        self.database: Optional[DatabaseManager] = None
        self.config: Optional[ConfigManager] = None
        self.logger: Optional[Logger] = None
        self.browser: Optional[BrowserManager] = None
        self.manager: Optional[DownloadManagerV2] = None

    def stop(self):
        self._stop_requested = True
        if self.manager is not None:
            self.manager.stop()

    def _should_stop(
        self,
        stop_callback: Optional[Callable[[], bool]] = None,
        is_stop_requested: Optional[Callable[[], bool]] = None,
    ) -> bool:
        if self._stop_requested:
            return True

        for callback in (stop_callback, is_stop_requested):
            if callable(callback):
                try:
                    if callback():
                        return True
                except Exception:
                    pass

        return False

    @staticmethod
    def _message(callback: Optional[Callable], text: Any):
        if callable(callback):
            callback(str(text))

    def _wait_for_login(
        self,
        message_callback=None,
        stop_callback=None,
        is_stop_requested=None,
    ):
        if self.browser is None:
            raise RuntimeError("Browser Manager not initialized.")

        deadline = time.monotonic() + self.login_timeout_seconds
        last_status_second = -5

        while time.monotonic() < deadline:
            if self._should_stop(stop_callback, is_stop_requested):
                return None

            page = self.browser.get_internet_page() or self.browser.get_page()

            if page is not None:
                try:
                    current_url = (page.url or "").lower()
                except Exception:
                    current_url = ""

                # Successful login normally leads to Home.aspx. Hidden ASP.NET
                # fields are used as a fallback because portal URLs can vary.
                if "home.aspx" in current_url and "login.aspx" not in current_url:
                    return page

                try:
                    has_viewstate = (
                        page.locator("input[name='__VIEWSTATE']").count() > 0
                    )
                    has_certificate_input = (
                        page.locator("input[name='txtCHARNUM']").count() > 0
                    )
                    if has_viewstate and has_certificate_input:
                        return page
                except Exception:
                    pass

            elapsed = self.login_timeout_seconds - int(deadline - time.monotonic())
            if elapsed - last_status_second >= 5:
                last_status_second = elapsed
                self._message(
                    message_callback,
                    "Chrome window में Internet portal login पूरा करें. "
                    f"Waiting: {elapsed}/{self.login_timeout_seconds} seconds",
                )

            time.sleep(0.25)

        raise RuntimeError(
            "Internet portal login timeout. Please start again and complete login."
        )

    def run(
        self,
        batch_id,
        progress_callback=None,
        message_callback=None,
        error_callback=None,
        current_item_callback=None,
        stop_callback=None,
        is_stop_requested=None,
    ) -> Dict[str, Any]:
        self._stop_requested = False

        try:
            self.logger = Logger(self.logger_file)
            self.config = ConfigManager()
            self.database = DatabaseManager(self.database_file)
            self.browser = BrowserManager(logger=self.logger)

            self._message(
                message_callback,
                "Starting dedicated Chrome session for Internet Download...",
            )

            opened = self.browser.start_internet_portal()
            if not opened:
                last_error = self.browser.last_error or "Internet portal did not open."
                raise RuntimeError(last_error)

            self._message(
                message_callback,
                "Internet portal opened. Complete login in the Chrome window.",
            )

            page = self._wait_for_login(
                message_callback=message_callback,
                stop_callback=stop_callback,
                is_stop_requested=is_stop_requested,
            )

            if page is None or self._should_stop(stop_callback, is_stop_requested):
                return {
                    "total": 0,
                    "processed": 0,
                    "downloaded": 0,
                    "failed": 0,
                    "skipped": 0,
                    "stopped": True,
                    "elapsed_seconds": 0,
                }

            self._message(message_callback, "Internet portal login detected.")

            self.manager = DownloadManagerV2(
                database=self.database,
                browser_manager=self.browser,
                config_manager=self.config,
                logger=self.logger,
            )

            return self.manager.run(
                batch_id=batch_id,
                progress_callback=progress_callback,
                message_callback=message_callback,
                error_callback=error_callback,
                current_item_callback=current_item_callback,
                stop_callback=lambda: self._should_stop(
                    stop_callback, is_stop_requested
                ),
            )

        finally:
            self.close()

    def close(self):
        self._stop_requested = True

        if self.browser is not None:
            try:
                self.browser.close()
            except Exception:
                pass
            self.browser = None

        if self.database is not None:
            try:
                self.database.close()
            except Exception:
                pass
            self.database = None
