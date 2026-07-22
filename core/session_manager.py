from datetime import datetime


class SessionManager:

    def __init__(self):

        self.reset()

    # ==========================================================
    # Reset Session
    # ==========================================================

    def reset(self):

        self.browser_running = False
        self.logged_in = False

        self.current_user = ""

        self.login_time = None
        self.last_activity = None

    # ==========================================================
    # Browser
    # ==========================================================

    def browser_started(self):

        self.browser_running = True
        self.update_activity()

    def browser_closed(self):

        self.browser_running = False
        self.logged_in = False
        self.update_activity()

    # ==========================================================
    # Login
    # ==========================================================

    def login_success(self, username):

        self.logged_in = True
        self.current_user = username

        self.login_time = datetime.now()

        self.update_activity()

    def logout(self):

        self.logged_in = False
        self.current_user = ""

        self.login_time = None

        self.update_activity()

    # ==========================================================
    # Activity
    # ==========================================================

    def update_activity(self):

        self.last_activity = datetime.now()

    # ==========================================================
    # Getters
    # ==========================================================

    def is_browser_running(self):

        return self.browser_running

    def is_logged_in(self):

        return self.logged_in

    def get_current_user(self):

        return self.current_user

    def get_login_time(self):

        return self.login_time

    def get_last_activity(self):

        return self.last_activity

    # ==========================================================
    # Session Information
    # ==========================================================

    def get_session_info(self):

        return {

            "browser_running": self.browser_running,

            "logged_in": self.logged_in,

            "current_user": self.current_user,

            "login_time": self.login_time,

            "last_activity": self.last_activity

        }