import json
from pathlib import Path


class ConfigManager:
    """
    CVAS Configuration Manager
    """

    def __init__(self):

        self.config_dir = Path("config")
        self.config_file = self.config_dir / "settings.json"

        self.default_config = {

            "theme": "light",

            "browser": "edge",

            "remember_me": False,

            "last_username": "",

            "download_path": "data/reports",

            "signed_path": "data/signed",

            "upload_path": "data/upload",

            "auto_login": False,

            "headless": False

        }

        self.config = {}

        self.load()

    # =====================================================

    def load(self):

        self.config_dir.mkdir(
            exist_ok=True
        )

        if not self.config_file.exists():

            self.config = self.default_config.copy()

            self.save()

            return

        try:

            with open(
                self.config_file,
                "r",
                encoding="utf-8"
            ) as f:

                self.config = json.load(f)

        except Exception:

            self.config = self.default_config.copy()

            self.save()

    # =====================================================

    def save(self):

        with open(
            self.config_file,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                self.config,
                f,
                indent=4,
                ensure_ascii=False
            )

    # =====================================================

    def get(self, key, default=None):

        return self.config.get(
            key,
            default
        )

    # =====================================================

    def set(self, key, value):

        self.config[key] = value

    # =====================================================

    def reset(self):

        self.config = self.default_config.copy()

        self.save()

    # =====================================================

    @property
    def username(self):

        return self.get("last_username")

    @username.setter
    def username(self, value):

        self.set("last_username", value)

    # =====================================================

    @property
    def remember_me(self):

        return self.get("remember_me")

    @remember_me.setter
    def remember_me(self, value):

        self.set("remember_me", value)

    # =====================================================

    @property
    def download_path(self):

        return self.get("download_path")

    @property
    def signed_path(self):

        return self.get("signed_path")

    @property
    def upload_path(self):

        return self.get("upload_path")