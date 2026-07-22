import keyring


class CredentialManager:

    SERVICE_NAME = "CVAS_v2"

    # ==================================================

    def save_credentials(
        self,
        username,
        password
    ):

        keyring.set_password(
            self.SERVICE_NAME,
            username,
            password
        )

    # ==================================================

    def get_password(
        self,
        username
    ):

        return keyring.get_password(
            self.SERVICE_NAME,
            username
        )

    # ==================================================

    def delete_credentials(
        self,
        username
    ):

        try:

            keyring.delete_password(
                self.SERVICE_NAME,
                username
            )

        except Exception:

            pass

    # ==================================================

    def credentials_exist(
        self,
        username
    ):

        password = self.get_password(username)

        return password is not None