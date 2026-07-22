import sqlite3
import threading

from pathlib import Path
from datetime import datetime
from typing import Iterable, Optional, Sequence, Union


class DatabaseManager:
    """
    Thread-safe SQLite manager for CVAS.

    प्रत्येक public database operation:
    - shared RLock के अंदर चलती है
    - fresh cursor बनाती है
    - write operation के बाद commit करती है
    """

    VALID_STATUSES = {
        "Pending",
        "In Progress",
        "Completed",
        "Failed",
        "Skipped"
    }

    STATUS_FIELDS = {
        "download_status",
        "sign_status",
        "upload_status"
    }

    def __init__(
        self,
        database_file: Optional[
            Union[str, Path]
        ] = None
    ):
        if database_file is None:
            self.database_dir = Path(
                "database"
            )
            self.database_file = (
                self.database_dir
                / "cvas.db"
            )
        else:
            self.database_file = Path(
                database_file
            )
            self.database_dir = (
                self.database_file.parent
            )

        self.database_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        self._lock = threading.RLock()
        self._closed = False

        self.connection = sqlite3.connect(
            self.database_file,
            check_same_thread=False,
            timeout=30
        )

        self.connection.row_factory = (
            sqlite3.Row
        )

        with self._lock:
            cursor = self.connection.cursor()

            cursor.execute(
                "PRAGMA foreign_keys = ON"
            )

            cursor.execute(
                "PRAGMA journal_mode = WAL"
            )

            cursor.execute(
                "PRAGMA synchronous = NORMAL"
            )

            cursor.execute(
                "PRAGMA busy_timeout = 30000"
            )

            cursor.close()

        self.create_database()

    # =====================================================
    # Internal helpers
    # =====================================================

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError(
                "Database connection is closed."
            )

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    @staticmethod
    def _row_to_dict(row):
        return (
            None
            if row is None
            else dict(row)
        )

    @staticmethod
    def _rows_to_dicts(rows):
        return [
            dict(row)
            for row in rows
        ]

    @classmethod
    def _normalise_status(
        cls,
        status: str
    ) -> str:
        if not status:
            return "Pending"

        status = str(
            status
        ).strip().title()

        aliases = {
            "Done": "Completed",
            "Success": "Completed",
            "Downloaded": "Completed",
            "Signed": "Completed",
            "Uploaded": "Completed",
            "Error": "Failed",
            "Fail": "Failed",
            "Processing": "In Progress"
        }

        status = aliases.get(
            status,
            status
        )

        if status not in cls.VALID_STATUSES:
            raise ValueError(
                f"Invalid status: {status}"
            )

        return status

    @classmethod
    def _validate_status_field(
        cls,
        field_name: str
    ) -> str:
        if field_name not in cls.STATUS_FIELDS:
            raise ValueError(
                "Invalid job status field: "
                f"{field_name}"
            )

        return field_name

    def _fetchone(
        self,
        query: str,
        params: Sequence = ()
    ):
        with self._lock:
            self._ensure_open()

            cursor = self.connection.cursor()

            try:
                cursor.execute(
                    query,
                    params
                )

                return cursor.fetchone()

            finally:
                cursor.close()

    def _fetchall(
        self,
        query: str,
        params: Sequence = ()
    ):
        with self._lock:
            self._ensure_open()

            cursor = self.connection.cursor()

            try:
                cursor.execute(
                    query,
                    params
                )

                return cursor.fetchall()

            finally:
                cursor.close()

    def _write(
        self,
        query: str,
        params: Sequence = ()
    ) -> tuple[int, int]:
        with self._lock:
            self._ensure_open()

            cursor = self.connection.cursor()

            try:
                cursor.execute(
                    query,
                    params
                )

                rowcount = cursor.rowcount
                lastrowid = cursor.lastrowid

                self.connection.commit()

                return (
                    rowcount,
                    lastrowid
                )

            except Exception:
                self.connection.rollback()
                raise

            finally:
                cursor.close()

    # =====================================================
    # Schema
    # =====================================================

    def create_database(self):
        with self._lock:
            self._ensure_open()

            cursor = self.connection.cursor()

            try:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS batches(
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        batch_name TEXT NOT NULL,
                        total_records INTEGER DEFAULT 0,
                        downloaded INTEGER DEFAULT 0,
                        signed INTEGER DEFAULT 0,
                        uploaded INTEGER DEFAULT 0,
                        failed INTEGER DEFAULT 0,
                        status TEXT DEFAULT 'Pending',
                        created_at TEXT,
                        updated_at TEXT
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS jobs(
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        batch_id INTEGER NOT NULL,
                        certificate_no TEXT NOT NULL,
                        applicant_name TEXT,
                        pdf_name TEXT,
                        pdf_path TEXT,
                        signed_pdf_path TEXT,
                        download_status TEXT DEFAULT 'Pending',
                        sign_status TEXT DEFAULT 'Pending',
                        upload_status TEXT DEFAULT 'Pending',
                        remarks TEXT,
                        retry_count INTEGER DEFAULT 0,
                        created_at TEXT,
                        updated_at TEXT,
                        FOREIGN KEY(batch_id)
                            REFERENCES batches(id)
                            ON DELETE CASCADE,
                        UNIQUE(batch_id, certificate_no)
                    )
                    """
                )

                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS
                    idx_jobs_batch_id
                    ON jobs(batch_id)
                    """
                )

                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS
                    idx_jobs_certificate_no
                    ON jobs(certificate_no)
                    """
                )

                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS
                    idx_jobs_status
                    ON jobs(
                        download_status,
                        sign_status,
                        upload_status
                    )
                    """
                )

                self._migrate_existing_database(
                    cursor
                )

                self.connection.commit()

            except Exception:
                self.connection.rollback()
                raise

            finally:
                cursor.close()

    def _migrate_existing_database(
        self,
        cursor
    ):
        cursor.execute(
            "PRAGMA table_info(batches)"
        )

        batch_columns = {
            row[1]
            for row in cursor.fetchall()
        }

        if "updated_at" not in batch_columns:
            cursor.execute(
                """
                ALTER TABLE batches
                ADD COLUMN updated_at TEXT
                """
            )

        cursor.execute(
            "PRAGMA table_info(jobs)"
        )

        job_columns = {
            row[1]
            for row in cursor.fetchall()
        }

        if "retry_count" not in job_columns:
            cursor.execute(
                """
                ALTER TABLE jobs
                ADD COLUMN retry_count
                INTEGER DEFAULT 0
                """
            )

    # =====================================================
    # Batch CRUD
    # =====================================================

    def create_batch(
        self,
        batch_name: str,
        total_records: int = 0
    ) -> int:
        now = self._now()

        _, lastrowid = self._write(
            """
            INSERT INTO batches
            (
                batch_name,
                total_records,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, 'Pending', ?, ?)
            """,
            (
                batch_name,
                int(total_records or 0),
                now,
                now
            )
        )

        return int(
            lastrowid
        )

    def get_batch(
        self,
        batch_id: int,
        as_dict: bool = False
    ):
        row = self._fetchone(
            """
            SELECT *
            FROM batches
            WHERE id = ?
            """,
            (batch_id,)
        )

        return (
            self._row_to_dict(row)
            if as_dict
            else row
        )

    def get_all_batches(
        self,
        as_dict: bool = False
    ):
        rows = self._fetchall(
            """
            SELECT *
            FROM batches
            ORDER BY id DESC
            """
        )

        return (
            self._rows_to_dicts(rows)
            if as_dict
            else rows
        )

    def update_batch_status(
        self,
        batch_id: int,
        status: str
    ):
        status = self._normalise_status(
            status
        )

        self._write(
            """
            UPDATE batches
            SET
                status = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                self._now(),
                batch_id
            )
        )

    def delete_batch(
        self,
        batch_id: int
    ):
        self._write(
            """
            DELETE FROM batches
            WHERE id = ?
            """,
            (batch_id,)
        )

    # =====================================================
    # Job CRUD
    # =====================================================

    def add_job(
        self,
        batch_id: int,
        certificate_no: str,
        applicant_name: str = "",
        pdf_name: str = "",
        pdf_path: str = ""
    ) -> Optional[int]:
        now = self._now()

        certificate_no = str(
            certificate_no
        ).strip()

        if not certificate_no:
            raise ValueError(
                "certificate_no cannot be blank"
            )

        try:
            _, lastrowid = self._write(
                """
                INSERT INTO jobs
                (
                    batch_id,
                    certificate_no,
                    applicant_name,
                    pdf_name,
                    pdf_path,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    certificate_no,
                    applicant_name,
                    pdf_name,
                    pdf_path,
                    now,
                    now
                )
            )

            self.recalculate_batch(
                batch_id
            )

            return int(
                lastrowid
            )

        except sqlite3.IntegrityError:
            return None

    def add_jobs(
        self,
        batch_id: int,
        certificate_list: Iterable
    ) -> dict:
        inserted = 0
        skipped = 0

        for item in certificate_list:
            if isinstance(item, dict):
                certificate_no = (
                    item.get("certificate_no")
                    or item.get("certificate")
                    or item.get("cert_no")
                )

                applicant_name = item.get(
                    "applicant_name",
                    ""
                )

                pdf_name = item.get(
                    "pdf_name",
                    ""
                )

                pdf_path = item.get(
                    "pdf_path",
                    ""
                )

            elif isinstance(
                item,
                (list, tuple)
            ):
                certificate_no = (
                    item[0]
                    if len(item) > 0
                    else ""
                )

                applicant_name = (
                    item[1]
                    if len(item) > 1
                    else ""
                )

                pdf_name = (
                    item[2]
                    if len(item) > 2
                    else ""
                )

                pdf_path = (
                    item[3]
                    if len(item) > 3
                    else ""
                )

            else:
                certificate_no = item
                applicant_name = ""
                pdf_name = ""
                pdf_path = ""

            job_id = self.add_job(
                batch_id,
                certificate_no,
                applicant_name,
                pdf_name,
                pdf_path
            )

            if job_id is None:
                skipped += 1
            else:
                inserted += 1

        self.recalculate_batch(
            batch_id
        )

        return {
            "inserted": inserted,
            "skipped": skipped
        }

    def get_job(
        self,
        certificate_no: str,
        batch_id: Optional[int] = None,
        as_dict: bool = False
    ):
        if batch_id is None:
            row = self._fetchone(
                """
                SELECT *
                FROM jobs
                WHERE certificate_no = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (certificate_no,)
            )
        else:
            row = self._fetchone(
                """
                SELECT *
                FROM jobs
                WHERE batch_id = ?
                  AND certificate_no = ?
                """,
                (
                    batch_id,
                    certificate_no
                )
            )

        return (
            self._row_to_dict(row)
            if as_dict
            else row
        )

    def get_job_by_id(
        self,
        job_id: int,
        as_dict: bool = False
    ):
        row = self._fetchone(
            """
            SELECT *
            FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        )

        return (
            self._row_to_dict(row)
            if as_dict
            else row
        )

    def get_jobs(
        self,
        batch_id: int,
        as_dict: bool = False
    ):
        rows = self._fetchall(
            """
            SELECT *
            FROM jobs
            WHERE batch_id = ?
            ORDER BY id
            """,
            (batch_id,)
        )

        return (
            self._rows_to_dicts(rows)
            if as_dict
            else rows
        )

    def get_jobs_by_status(
        self,
        batch_id: int,
        field_name: str,
        status: str,
        as_dict: bool = False
    ):
        field_name = (
            self._validate_status_field(
                field_name
            )
        )

        status = self._normalise_status(
            status
        )

        rows = self._fetchall(
            f"""
            SELECT *
            FROM jobs
            WHERE batch_id = ?
              AND {field_name} = ?
            ORDER BY id ASC
            """,
            (
                batch_id,
                status
            )
        )

        return (
            self._rows_to_dicts(rows)
            if as_dict
            else rows
        )

    def job_exists(
        self,
        certificate_no: str,
        batch_id: Optional[int] = None
    ) -> bool:
        if batch_id is None:
            row = self._fetchone(
                """
                SELECT id
                FROM jobs
                WHERE certificate_no = ?
                LIMIT 1
                """,
                (certificate_no,)
            )
        else:
            row = self._fetchone(
                """
                SELECT id
                FROM jobs
                WHERE batch_id = ?
                  AND certificate_no = ?
                LIMIT 1
                """,
                (
                    batch_id,
                    certificate_no
                )
            )

        return row is not None

    def update_job_status(
        self,
        job_id: int,
        field_name: str,
        status: str,
        remarks: Optional[str] = None
    ):
        field_name = (
            self._validate_status_field(
                field_name
            )
        )

        status = self._normalise_status(
            status
        )

        now = self._now()

        if remarks is None:
            self._write(
                f"""
                UPDATE jobs
                SET
                    {field_name} = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    now,
                    job_id
                )
            )
        else:
            self._write(
                f"""
                UPDATE jobs
                SET
                    {field_name} = ?,
                    remarks = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    remarks,
                    now,
                    job_id
                )
            )

        self._recalculate_batch_from_job(
            job_id
        )

    def get_job_by_certificate(
        self,
        certificate_no: str,
        as_dict: bool = False
    ):
        return self.get_job(
            certificate_no=certificate_no,
            as_dict=as_dict
        )

    # =====================================================
    # Upload operations
    # =====================================================

    def mark_upload_completed(
        self,
        job_id: int,
        remarks: str = "Portal upload verified"
    ):
        self._write(
            """
            UPDATE jobs
            SET
                upload_status = 'Completed',
                remarks = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                remarks,
                self._now(),
                job_id
            )
        )

        self._recalculate_batch_from_job(
            job_id
        )

        return True

    def mark_upload_failed(
        self,
        job_id: int,
        remarks: str
    ):
        self._write(
            """
            UPDATE jobs
            SET
                upload_status = 'Failed',
                remarks = ?,
                retry_count =
                    COALESCE(retry_count, 0) + 1,
                updated_at = ?
            WHERE id = ?
            """,
            (
                str(remarks),
                self._now(),
                job_id
            )
        )

        self._recalculate_batch_from_job(
            job_id
        )

        return True

    def reset_failed_upload_jobs(self):
        row = self._fetchone(
            """
            SELECT COUNT(*)
            FROM jobs
            WHERE upload_status = 'Failed'
              AND sign_status = 'Completed'
            """
        )

        failed_count = (
            int(row[0])
            if row
            else 0
        )

        if failed_count > 0:
            self._write(
                """
                UPDATE jobs
                SET
                    upload_status = 'Pending',
                    remarks = NULL,
                    updated_at = ?
                WHERE upload_status = 'Failed'
                  AND sign_status = 'Completed'
                """,
                (self._now(),)
            )

        return failed_count

    def get_pending_upload_jobs(
        self,
        max_retry: int = 3,
        as_dict: bool = True
    ):
        rows = self._fetchall(
            """
            SELECT *
            FROM jobs
            WHERE sign_status = 'Completed'
              AND upload_status != 'Completed'
              AND COALESCE(retry_count, 0) < ?
            ORDER BY id ASC
            """,
            (max_retry,)
        )

        return (
            self._rows_to_dicts(rows)
            if as_dict
            else rows
        )

    def get_upload_summary(self):
        row = self._fetchone(
            """
            SELECT
                COUNT(*) AS total,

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
                        WHEN sign_status = 'Completed'
                         AND upload_status != 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending_upload,

                SUM(
                    CASE
                        WHEN upload_status = 'Failed'
                        THEN 1
                        ELSE 0
                    END
                ) AS failed
            FROM jobs
            """
        )

        if row is None:
            return {
                "total": 0,
                "signed": 0,
                "uploaded": 0,
                "pending_upload": 0,
                "failed": 0
            }

        data = dict(
            row
        )

        return {
            "total": int(
                data.get("total") or 0
            ),
            "signed": int(
                data.get("signed") or 0
            ),
            "uploaded": int(
                data.get("uploaded") or 0
            ),
            "pending_upload": int(
                data.get("pending_upload") or 0
            ),
            "failed": int(
                data.get("failed") or 0
            )
        }

    # =====================================================
    # Paths / status shortcuts
    # =====================================================

    def update_job_paths(
        self,
        job_id: int,
        pdf_name=None,
        pdf_path=None,
        signed_pdf_path=None
    ):
        updates = []
        params = []

        if pdf_name is not None:
            updates.append(
                "pdf_name = ?"
            )
            params.append(
                pdf_name
            )

        if pdf_path is not None:
            updates.append(
                "pdf_path = ?"
            )
            params.append(
                pdf_path
            )

        if signed_pdf_path is not None:
            updates.append(
                "signed_pdf_path = ?"
            )
            params.append(
                signed_pdf_path
            )

        if not updates:
            return

        updates.append(
            "updated_at = ?"
        )

        params.append(
            self._now()
        )

        params.append(
            job_id
        )

        self._write(
            f"""
            UPDATE jobs
            SET {", ".join(updates)}
            WHERE id = ?
            """,
            params
        )

    def mark_downloaded(
        self,
        job_id: int,
        pdf_name: str = "",
        pdf_path: str = ""
    ):
        self.update_job_paths(
            job_id,
            pdf_name=(
                pdf_name or None
            ),
            pdf_path=(
                pdf_path or None
            )
        )

        self.update_job_status(
            job_id,
            "download_status",
            "Completed"
        )

    def mark_signed(
        self,
        job_id: int,
        signed_pdf_path: str = ""
    ):
        self.update_job_paths(
            job_id,
            signed_pdf_path=(
                signed_pdf_path or None
            )
        )

        self.update_job_status(
            job_id,
            "sign_status",
            "Completed"
        )

    def mark_uploaded(
        self,
        job_id: int
    ):
        self.update_job_status(
            job_id,
            "upload_status",
            "Completed"
        )

    def mark_failed(
        self,
        job_id: int,
        field_name: str,
        remarks: str = ""
    ):
        field_name = (
            self._validate_status_field(
                field_name
            )
        )

        self._write(
            """
            UPDATE jobs
            SET
                retry_count =
                    COALESCE(retry_count, 0) + 1
            WHERE id = ?
            """,
            (job_id,)
        )

        self.update_job_status(
            job_id,
            field_name,
            "Failed",
            remarks=remarks
        )

    def reset_job(
        self,
        job_id: int
    ):
        self._write(
            """
            UPDATE jobs
            SET
                download_status = 'Pending',
                sign_status = 'Pending',
                upload_status = 'Pending',
                remarks = NULL,
                retry_count = 0,
                updated_at = ?
            WHERE id = ?
            """,
            (
                self._now(),
                job_id
            )
        )

        self._recalculate_batch_from_job(
            job_id
        )

    def delete_job(
        self,
        job_id: int
    ):
        job = self.get_job_by_id(
            job_id,
            as_dict=True
        )

        self._write(
            """
            DELETE FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        )

        if job:
            self.recalculate_batch(
                job["batch_id"]
            )

    # =====================================================
    # Batch calculations
    # =====================================================

    def get_batch_counts(
        self,
        batch_id: int
    ) -> dict:
        row = self._fetchone(
            """
            SELECT
                COUNT(*) AS total_records,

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
                        WHEN upload_status != 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending
            FROM jobs
            WHERE batch_id = ?
            """,
            (batch_id,)
        )

        return {
            "total_records": int(
                row["total_records"] or 0
            ),
            "downloaded": int(
                row["downloaded"] or 0
            ),
            "signed": int(
                row["signed"] or 0
            ),
            "uploaded": int(
                row["uploaded"] or 0
            ),
            "failed": int(
                row["failed"] or 0
            ),
            "pending": int(
                row["pending"] or 0
            )
        }

    def recalculate_batch(
        self,
        batch_id: int
    ):
        counts = self.get_batch_counts(
            batch_id
        )

        if counts["total_records"] == 0:
            status = "Pending"
        elif counts["failed"] > 0:
            status = "Failed"
        elif (
            counts["uploaded"]
            == counts["total_records"]
        ):
            status = "Completed"
        elif (
            counts["downloaded"]
            or counts["signed"]
            or counts["uploaded"]
        ):
            status = "In Progress"
        else:
            status = "Pending"

        self._write(
            """
            UPDATE batches
            SET
                total_records = ?,
                downloaded = ?,
                signed = ?,
                uploaded = ?,
                failed = ?,
                status = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                counts["total_records"],
                counts["downloaded"],
                counts["signed"],
                counts["uploaded"],
                counts["failed"],
                status,
                self._now(),
                batch_id
            )
        )

    def _recalculate_batch_from_job(
        self,
        job_id: int
    ):
        row = self._fetchone(
            """
            SELECT batch_id
            FROM jobs
            WHERE id = ?
            """,
            (job_id,)
        )

        if row:
            self.recalculate_batch(
                row["batch_id"]
            )

    # =====================================================
    # Dashboard
    # =====================================================

    def get_dashboard_stats(self) -> dict:
        total_batches_row = self._fetchone(
            """
            SELECT COUNT(*) AS total_batches
            FROM batches
            """
        )

        total_jobs_row = self._fetchone(
            """
            SELECT COUNT(*) AS total_jobs
            FROM jobs
            """
        )

        row = self._fetchone(
            """
            SELECT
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
                        WHEN upload_status != 'Completed'
                        THEN 1
                        ELSE 0
                    END
                ) AS pending
            FROM jobs
            """
        )

        return {
            "total_batches": int(
                total_batches_row[
                    "total_batches"
                ] or 0
            ),
            "total_jobs": int(
                total_jobs_row[
                    "total_jobs"
                ] or 0
            ),
            "pending": int(
                row["pending"] or 0
            ),
            "downloaded": int(
                row["downloaded"] or 0
            ),
            "signed": int(
                row["signed"] or 0
            ),
            "uploaded": int(
                row["uploaded"] or 0
            ),
            "failed": int(
                row["failed"] or 0
            )
        }

    # =====================================================
    # Compatibility execute
    # =====================================================

    def execute(
        self,
        query: str,
        params: Sequence = ()
    ):
        """
        Existing managers के compatibility हेतु cursor return करता है।

        Cursor caller के fetchone/fetchall तक usable रहेगा।
        सभी calls shared RLock से serialize की जाती हैं।
        """

        with self._lock:
            self._ensure_open()

            cursor = self.connection.cursor()
            cursor.execute(
                query,
                params
            )

            if not query.lstrip().upper().startswith(
                ("SELECT", "PRAGMA", "WITH")
            ):
                self.connection.commit()

            return cursor

    # =====================================================
    # Close
    # =====================================================

    def close(self):
        with self._lock:
            if self._closed:
                return

            if getattr(
                self,
                "connection",
                None
            ):
                self.connection.close()

            self._closed = True