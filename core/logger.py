from datetime import datetime
from pathlib import Path


class Logger:

    def __init__(self, log_file="logs/cvas.log"):
        self.log_file = Path(log_file)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def _write(self, level, message):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{now}] [{level}] {message}"

        print(line)

        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def info(self, message):
        self._write("INFO", message)

    def success(self, message):
        self._write("SUCCESS", message)

    def warning(self, message):
        self._write("WARNING", message)

    def error(self, message):
        self._write("ERROR", message)

    def debug(self, message):
        self._write("DEBUG", message)