import re
import subprocess
from pathlib import Path


class SignerManager:

    def __init__(
        self,
        database,
        config_manager,
        logger=None
    ):
        self.database = database
        self.config = config_manager
        self.logger = logger

        self.project_root = Path.cwd()

        self.signer_dir = (
            self.project_root
            / "tools"
            / "bulk_signer"
        )

        self.run_bat = (
            self.signer_dir
            / "RUN.bat"
        )

        self.download_dir = Path(
            self.config.download_path
        )

        self.default_signed_dir = (
            self.download_dir
            / "SIGNED_PDF"
        )

    # =====================================================
    # Logging
    # =====================================================

    def log(self, message):
        if self.logger:
            self.logger.info(
                str(message)
            )

    # =====================================================
    # Launch Java signer
    # =====================================================

    def launch_signer(self):
        if not self.run_bat.exists():
            raise FileNotFoundError(
                "RUN.bat नहीं मिली। "
                "Bulk signer utility को "
                "tools/bulk_signer folder में extract करें।"
            )

        subprocess.Popen(
            ["cmd", "/c", str(self.run_bat)],
            cwd=str(self.signer_dir),
            creationflags=(
                subprocess.CREATE_NEW_CONSOLE
                if hasattr(
                    subprocess,
                    "CREATE_NEW_CONSOLE"
                )
                else 0
            )
        )

        self.log(
            "Java Bulk Sign Utility launched."
        )

        return True

    # =====================================================
    # Signed folder detection
    # =====================================================

    def find_signed_folders(self):
        """
        Download folder के अंदर SIGNED_PDF/signed_pdf folder खोजता है।
        """

        candidates = []

        if self.default_signed_dir.exists():
            candidates.append(
                self.default_signed_dir
            )

        for child in self.download_dir.glob("*"):
            if (
                child.is_dir()
                and child.name.lower()
                in {
                    "signed_pdf",
                    "signedpdf",
                    "signed"
                }
            ):
                if child not in candidates:
                    candidates.append(
                        child
                    )

        return candidates

    # =====================================================
    # Signed files scan
    # =====================================================

    def scan_signed_files(self):
        folders = self.find_signed_folders()

        signed_files = []

        for folder in folders:
            for pdf_file in folder.glob("*.pdf"):
                match = re.fullmatch(
                    r"(\d{8,15})_sign\.pdf",
                    pdf_file.name,
                    flags=re.IGNORECASE
                )

                if not match:
                    continue

                certificate_no = (
                    match.group(1)
                )

                signed_files.append({
                    "certificate_no": certificate_no,
                    "file_name": pdf_file.name,
                    "file_path": str(
                        pdf_file.resolve()
                    ),
                    "size": pdf_file.stat().st_size
                })

        return signed_files

    # =====================================================
    # Database update
    # =====================================================

    def update_signed_status(self):
        signed_files = self.scan_signed_files()

        scanned = len(signed_files)
        updated = 0
        skipped = 0
        missing_jobs = 0
        corrupt = 0

        for item in signed_files:
            certificate_no = item[
                "certificate_no"
            ]

            signed_path = item[
                "file_path"
            ]

            if item["size"] < 5000:
                corrupt += 1
                continue

            job = self.database.get_job(
                certificate_no=certificate_no,
                as_dict=True
            )

            if not job:
                missing_jobs += 1
                continue

            if (
                job.get("sign_status")
                == "Completed"
                and job.get(
                    "signed_pdf_path"
                )
                == signed_path
            ):
                skipped += 1
                continue

            self.database.update_job_paths(
                job_id=job["id"],
                signed_pdf_path=signed_path
            )

            self.database.update_job_status(
                job_id=job["id"],
                field_name="sign_status",
                status="Completed",
                remarks=None
            )

            updated += 1

            self.log(
                f"Signed status updated: "
                f"{certificate_no}"
            )

        return {
            "scanned": scanned,
            "updated": updated,
            "skipped": skipped,
            "missing_jobs": missing_jobs,
            "corrupt": corrupt,
            "folders": [
                str(folder)
                for folder
                in self.find_signed_folders()
            ]
        }

    # =====================================================
    # Summary
    # =====================================================

    def get_sign_summary(self):
        cursor = self.database.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(
                    CASE
                        WHEN download_status='Completed'
                        THEN 1 ELSE 0
                    END
                ) AS downloaded,
                SUM(
                    CASE
                        WHEN sign_status='Completed'
                        THEN 1 ELSE 0
                    END
                ) AS signed,
                SUM(
                    CASE
                        WHEN download_status='Completed'
                         AND sign_status!='Completed'
                        THEN 1 ELSE 0
                    END
                ) AS pending_sign
            FROM jobs
            """
        )

        row = cursor.fetchone()

        if not row:
            return {
                "total": 0,
                "downloaded": 0,
                "signed": 0,
                "pending_sign": 0
            }

        try:
            row = dict(row)

            return {
                "total": int(
                    row.get("total") or 0
                ),
                "downloaded": int(
                    row.get("downloaded") or 0
                ),
                "signed": int(
                    row.get("signed") or 0
                ),
                "pending_sign": int(
                    row.get("pending_sign") or 0
                )
            }

        except Exception:
            return {
                "total": int(
                    row[0] or 0
                ),
                "downloaded": int(
                    row[1] or 0
                ),
                "signed": int(
                    row[2] or 0
                ),
                "pending_sign": int(
                    row[3] or 0
                )
            }