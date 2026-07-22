PORTAL_URL = "https://ts.uppolice.gov.in/Certificate_v2/Login.aspx"


class LoginAutomation:

    def __init__(self, browser_manager, logger=None):
        self.browser_manager = browser_manager
        self.logger = logger

    def log(self, message):
        if self.logger:
            self.logger.info(message)

    def open_login_page(self):
        page = self.browser_manager.get_page()

        if page is None:
            raise Exception("Browser not started.")

        page.goto(PORTAL_URL, wait_until="networkidle")
        self.log("TS Portal login page opened.")
        return True

    def is_logged_in(self):
        page = self.browser_manager.get_page()

        if page is None:
            return False

        try:
            url = page.url.lower()

            if "login.aspx" not in url:
                return True

            logout_links = page.locator("text=Logout").count()
            dashboard_text = page.locator("text=Dashboard").count()

            return logout_links > 0 or dashboard_text > 0

        except Exception:
            return False

    def wait_for_manual_login(self, timeout_seconds=120):
        page = self.browser_manager.get_page()

        if page is None:
            raise Exception("Browser not started.")

        self.log("Waiting for manual login...")

        for _ in range(timeout_seconds):
            if self.is_logged_in():
                self.log("Login detected successfully.")
                return True

            page.wait_for_timeout(1000)

        raise Exception("Login timeout. Please login manually and try again.")

    def ensure_login(self):
        if not self.browser_manager.get_page():
            if not self.browser_manager.start():
                raise Exception("Unable to start browser.")

        self.open_login_page()

        if self.is_logged_in():
            self.log("Already logged in.")
            return True

        return self.wait_for_manual_login()