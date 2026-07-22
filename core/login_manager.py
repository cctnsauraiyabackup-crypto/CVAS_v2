from core.config_manager import ConfigManager
from core.credential_manager import CredentialManager


class LoginManager:

    def __init__(self):

        self.config = ConfigManager()
        self.credentials = CredentialManager()

    # ==================================================

    def save_login(
        self,
        username,
        password,
        remember_me,
        auto_login
    ):

        self.config.username = username

        self.config.set(
            "remember_me",
            remember_me
        )

        self.config.set(
            "auto_login",
            auto_login
        )

        self.config.save()

        if remember_me:

            self.credentials.save_credentials(
                username,
                password
            )

        else:

            self.credentials.delete_credentials(
                username
            )

    # ==================================================

    def get_saved_username(self):

        return self.config.get(
            "last_username",
            ""
        )

    # ==================================================

    def get_saved_password(self):

        username = self.get_saved_username()

        if username == "":

            return ""

        password = self.credentials.get_password(
            username
        )

        if password is None:

            return ""

        return password

    # ==================================================

    def remember_me(self):

        return self.config.get(
            "remember_me",
            False
        )

    # ==================================================

    def auto_login(self):

        return self.config.get(
            "auto_login",
            False
        )

    # ==================================================

    def logout(self):

        self.config.set(
            "auto_login",
            False
        )

        self.config.save()

    # ==================================================

    def clear_saved_login(self):

        username = self.get_saved_username()

        if username:

            self.credentials.delete_credentials(
                username
            )

        self.config.username = ""

        self.config.set(
            "remember_me",
            False
        )

        self.config.set(
            "auto_login",
            False
        )

        self.config.save()

    # ==================================================

    def has_saved_credentials(self):

        username = self.get_saved_username()

        if username == "":

            return False

        return self.credentials.credentials_exist(
            username
        )