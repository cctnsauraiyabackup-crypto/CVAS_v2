import time
from urllib import error

from playwright.sync_api import sync_playwright


INTERNET_LOGIN_URL = (
    "https://ts.uppolice.gov.in/"
    "Certificate_v2/Login.aspx"
)

VPN_LOGIN_URL = (
    "http://10.135.55.21/"
    "CCTNSWeb/Login.aspx"
)


class BrowserManager:

    def __init__(self, logger=None):
        self.logger = logger

        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

        self.is_running = False
        self.last_error = ""

    # =====================================================
    # Logger helpers
    # =====================================================

    def _log_info(self, message):
        if self.logger:
            self.logger.info(str(message))

    def _log_success(self, message):
        if self.logger:
            self.logger.success(str(message))

    def _log_warning(self, message):
        if self.logger:
            self.logger.warning(str(message))

    def _log_error(self, message):
        if self.logger:
            self.logger.error(str(message))

    # =====================================================
    # Browser startup
    # =====================================================

    def start(self, start_url=None):
        self.last_error = ""

        if self.is_running and self.context:
            if start_url:
                return self.open(start_url)

            return True

        try:
            self._log_info(
                "Starting Google Chrome..."
            )

            self.playwright = sync_playwright().start()

            try:
                self.browser = self.playwright.chromium.launch(
                    channel="chrome",
                    headless=False,
                    args=[
                        "--start-maximized",
                        "--disable-popup-blocking",
                        "--ignore-certificate-errors"
                    ]
                )

            except Exception as chrome_error:
                self._log_warning(
                    f"Chrome channel launch failed: {chrome_error}"
                )

            # Installed Chrome detect न हो तो Playwright Chromium fallback
                self.browser = self.playwright.chromium.launch(
                    headless=False,
                    args=[
                        "--start-maximized",
                        "--disable-popup-blocking",
                        "--ignore-certificate-errors"
                    ]
                )

            self.context = self.browser.new_context(
                accept_downloads=True,
                viewport=None,
                ignore_https_errors=True
            )

            self.page = self.context.new_page()
            self.is_running = True

            if start_url:
                navigation_result = self._goto_page(
                    page=self.page,
                    url=start_url,
                    timeout=60000
                )

                if not navigation_result:
                    self.last_error = (
                        f"Browser started but URL did not open: {start_url}"
                    )

                # Browser खुला रहेगा
                return False

            self._log_success(
            "Google Chrome Started."
            )
            return True

        except Exception as error:
            self.last_error = str(error)

            self._log_error(
                f"Browser start failed: {error}"
            )

        try:
            if self.context:
                self.context.close()
        except Exception:
            pass

        try:
            if self.browser:
                self.browser.close()
        except Exception:
            pass

        try:
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass

        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.is_running = False

        return False
    # =====================================================
    # Safe navigation
    # =====================================================

    def _goto_page(
        self,
        page,
        url,
        timeout=45000
    ):
        """
        Portal पर safe navigation करता है।

        धीमे portal पर timeout होने के बाद भी address bar में
        requested host पहुँच गया हो तो navigation successful मानी जाएगी।
        """

        current_url = ""

        try:
            page.goto(
                url,
                wait_until="commit",
                timeout=timeout
            )

            return True

        except Exception as error:
            try:
                current_url = page.url or ""
            except Exception:
                current_url = ""

            requested_host = ""

            if "10.135.55.21" in url:
                requested_host = "10.135.55.21"

            elif "ts.uppolice.gov.in" in url:
                requested_host = "ts.uppolice.gov.in"

            if (
                requested_host
                and requested_host.lower()
                in current_url.lower()
            ):
                self._log_warning(
                    "Portal loading timed out, "
                    "but requested URL was reached: "
                    f"{current_url}"
                )

                return True

            self._log_error(
            f"Navigation failed for {url}: {error}"
        )

        return False

    # =====================================================
    # Internet portal
    # =====================================================

    def start_internet_portal(self):
        internet_page = self.get_internet_page()

        if internet_page is not None:
            self.page = internet_page

            try:
                internet_page.bring_to_front()
            except Exception:
                pass

            return True

        if not self.is_running or not self.context:
            return self.start(
                INTERNET_LOGIN_URL
            )

        try:
            self.page = self.context.new_page()

            success = self._goto_page(
                page=self.page,
                url=INTERNET_LOGIN_URL,
                timeout=60000
            )

            if success:
                try:
                    self.page.bring_to_front()
                except Exception:
                    pass

            return success

        except Exception as error:
            self._log_error(
                f"Internet portal open failed: {error}"
            )

            return False
    # =====================================================
    # VPN CCTNS portal
    # =====================================================

    def start_vpn_portal(self):
        self.last_error = ""

        try:
            if not self.is_running or not self.context:
                started = self.start()

                if not started:
                    if not self.last_error:
                        self.last_error = (
                            "Browser could not be started."
                        )
                        return False

            logged_in_page = self.get_cctns_page()

            if logged_in_page is not None:
                self.page = logged_in_page

                try:
                    self.page.bring_to_front()
                except Exception:
                    pass

                return True

            login_page = self.get_cctns_login_page()

            if login_page is not None:
                self.page = login_page

                try:
                    self.page.bring_to_front()
                except Exception:
                    pass

                return True

            self.page = self.context.new_page()

            opened = self._goto_page(
                page=self.page,
                url=VPN_LOGIN_URL,
                timeout=60000
            )

            if not opened:
                self.last_error = (
                    "Chrome started, but CCTNS login URL could not be opened."
                )
                return False

            try:
                self.page.bring_to_front()
            except Exception:
                pass

            self._log_success(
                "VPN CCTNS Login Page Opened."
            )

            return True

        except Exception as error:
            self.last_error = str(error)

            self._log_error(
                f"VPN portal open failed: {error}"
            )

            return False
    # =====================================================
    # Generic URL open
    # =====================================================

    def open(self, url):
        if not self.is_running or not self.context:
            return self.start(url)

        try:
            target_page = self.page

            if target_page is None:
                target_page = (
                    self.context.new_page()
                )

                self.page = target_page

            success = self._goto_page(
                target_page,
                url,
                timeout=45000
            )

            if success:
                try:
                    target_page.bring_to_front()
                except Exception:
                    pass

                self._log_info(
                    f"Opening: {url}"
                )

            return success

        except Exception as error:
            self._log_error(
                f"Unable to open {url}: {error}"
            )

            return False

    # =====================================================
    # CCTNS login detection
    # =====================================================

    def is_cctns_logged_in(
        self,
        page=None
    ):
        """
        केवल URL नहीं, page content से भी login detect करता है।
        CCTNS में कई login/logout postback होने के कारण यह जरूरी है।
        """

        if page is None:
            page = self.page

        if page is None:
            return False

        try:
            if page.is_closed():
                return False
        except Exception:
            return False

        current_url = ""

        try:
            current_url = (
                page.url or ""
            ).lower()
        except Exception:
            pass

        if (
            "/cctnsweb/home.aspx"
            in current_url
            or "/cctnsweb/citizen/"
            in current_url
        ):
            return True

        logged_in_markers = [
            "text=नागरिक सेवाएं",
            "text=नागरिक सेवायें",
            "text=जनरल डायरी",
            "text=पंजीकरण",
            "text=अनुसंधान",
            "text=अभियोजन",
            "text=रिपोर्ट",
            "text=रजिस्टर",
            "text=खोज और प्रश्न",
            "text=आपका स्वागत है",
            "text=कार्यालय का नाम"
        ]

        for selector in logged_in_markers:
            try:
                locator = (
                    page.locator(
                        selector
                    ).first
                )

                if (
                    locator.count() > 0
                    and locator.is_visible()
                ):
                    return True

            except Exception:
                continue

        try:
            for frame in page.frames:
                for selector in logged_in_markers:
                    try:
                        locator = (
                            frame.locator(
                                selector
                            ).first
                        )

                        if (
                            locator.count() > 0
                            and locator.is_visible()
                        ):
                            return True

                    except Exception:
                        continue

        except Exception:
            pass

        return False

    def wait_for_cctns_login(
        self,
        timeout_seconds=180,
        status_callback=None
    ):
        """
        CCTNS login को अधिकतम दिए गए seconds तक detect करता है।
        """

        if not self.context:
            return None

        for elapsed in range(
            timeout_seconds
        ):
            cctns_page = (
                self.get_cctns_page()
            )

            if cctns_page is not None:
                self.page = cctns_page

                if status_callback:
                    status_callback(
                        "CCTNS login successfully detected."
                    )

                return cctns_page

            if (
                status_callback
                and elapsed % 5 == 0
            ):
                status_callback(
                    "CCTNS login की प्रतीक्षा जारी है... "
                    f"{elapsed}/{timeout_seconds} seconds"
                )

            time.sleep(1)

        return None

    # =====================================================
    # Page detection
    # =====================================================

    def get_cctns_page(self):
        """
        सभी Playwright tabs में वास्तविक logged-in CCTNS page खोजता है।
        """

        if not self.context:
            return None

        pages = list(
            self.context.pages
        )

        for browser_page in reversed(
            pages
        ):
            try:
                current_url = (
                    browser_page.url or ""
                ).lower()

                if (
                    "10.135.55.21/cctnsweb/"
                    not in current_url
                ):
                    continue

                if self.is_cctns_logged_in(
                    browser_page
                ):
                    self.page = browser_page

                    try:
                        browser_page.bring_to_front()
                    except Exception:
                        pass

                    return browser_page

            except Exception:
                continue

        return None

    def get_cctns_login_page(self):
        if not self.context:
            return None

        for browser_page in reversed(
            self.context.pages
        ):
            try:
                current_url = (
                    browser_page.url or ""
                ).lower()

                if (
                    "10.135.55.21/cctnsweb/"
                    in current_url
                    and "login.aspx"
                    in current_url
                ):
                    return browser_page

            except Exception:
                continue

        return None

    def get_internet_page(self):
        if not self.context:
            return None

        for browser_page in reversed(
            self.context.pages
        ):
            try:
                current_url = (
                    browser_page.url or ""
                ).lower()

                if (
                    "ts.uppolice.gov.in/"
                    "certificate_v2/"
                    in current_url
                ):
                    return browser_page

            except Exception:
                continue

        return None

    def get_page(self):
        """
        Priority:
        1. Logged-in CCTNS tab
        2. Current page
        3. Latest non-empty tab
        """

        cctns_page = (
            self.get_cctns_page()
        )

        if cctns_page is not None:
            return cctns_page

        if self.page is not None:
            try:
                if (
                    not self.page.is_closed()
                    and self.page.url
                    and self.page.url
                    != "about:blank"
                ):
                    return self.page

            except Exception:
                pass

        if self.context:
            for browser_page in reversed(
                self.context.pages
            ):
                try:
                    if (
                        not browser_page.is_closed()
                        and browser_page.url
                        and browser_page.url
                        != "about:blank"
                    ):
                        self.page = browser_page
                        return browser_page

                except Exception:
                    continue

        return None

    def get_all_page_urls(self):
        urls = []

        if not self.context:
            return urls

        for browser_page in (
            self.context.pages
        ):
            try:
                urls.append(
                    browser_page.url
                )
            except Exception:
                continue

        return urls

    # =====================================================
    # VPN connectivity check
    # =====================================================

    def check_vpn_portal(self):
        if self.get_cctns_page() is not None:
            return True

        if self.get_cctns_login_page() is not None:
            return True

        if not self.context:
            return False

        test_page = None

        try:
            test_page = (
                self.context.new_page()
            )

            success = self._goto_page(
                test_page,
                VPN_LOGIN_URL,
                timeout=15000
            )

            if success:
                current_url = (
                    test_page.url or ""
                )

                return (
                    "10.135.55.21"
                    in current_url
                )

            return False

        except Exception as error:
            self._log_warning(
                f"VPN connectivity check failed: {error}"
            )

            return False

        finally:
            if test_page is not None:
                try:
                    test_page.close()
                except Exception:
                    pass

    # =====================================================
    # Refresh
    # =====================================================

    def refresh(self):
        browser_page = self.get_page()

        if browser_page is None:
            return False

        try:
            browser_page.reload(
                wait_until="domcontentloaded",
                timeout=30000
            )

            self._log_info(
                "Browser Refreshed."
            )

            return True

        except Exception as error:
            self._log_error(
                f"Browser refresh failed: {error}"
            )

            return False

    # =====================================================
    # Close browser
    # =====================================================

    def close(self):
        try:
            if self.context:
                self.context.close()

            if self.browser:
                self.browser.close()

            if self.playwright:
                self.playwright.stop()

        except Exception as error:
            self._log_error(
                f"Browser close error: {error}"
            )

        finally:
            self.playwright = None
            self.browser = None
            self.context = None
            self.page = None
            self.is_running = False

            self._log_info(
                "Browser Closed."
            )