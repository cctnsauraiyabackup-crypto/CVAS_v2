import csv
from pathlib import Path
from openpyxl import load_workbook


class ExcelManager:
    CERTIFICATE_COLUMNS = [
        "certificate no",
        "certificate number",
        "certificate",
        "cert no",
        "cert",
        "application no",
        "application number",
        "character certificate no",
        "चरित्र प्रमाणपत्र संख्या",
        "प्रमाणपत्र संख्या"
    ]

    def __init__(self, database=None, logger=None):
        self.database = database
        self.logger = logger

    def log(self, message):
        if self.logger:
            self.logger.info(str(message))

    def read_file(self, file_path):
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        ext = file_path.suffix.lower()

        if ext == ".csv":
            return self.read_csv(file_path)

        if ext in [".xlsx", ".xlsm"]:
            return self.read_xlsx(file_path)

        if ext == ".xls":
            raise Exception(".xls old format supported nahi hai. File ko .xlsx me save karke import karein.")

        raise Exception(f"Unsupported file type: {ext}")

    def read_csv(self, file_path):
        rows = []

        with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)

            for row in reader:
                rows.append(row)

        return self.parse_rows(rows)

    def read_xlsx(self, file_path):
        workbook = load_workbook(file_path, read_only=True, data_only=True)
        sheet = workbook.active

        rows = []

        for row in sheet.iter_rows(values_only=True):
            rows.append(list(row))

        workbook.close()

        return self.parse_rows(rows)

    def parse_rows(self, rows):
        if not rows:
            raise Exception("Excel file is empty.")

        header_index = self.find_header_row(rows)

        if header_index is None:
            raise Exception("Certificate No column not found.")

        headers = rows[header_index]
        certificate_index = self.find_certificate_column(headers)

        records = []

        for row_no, row in enumerate(rows[header_index + 1:], start=header_index + 2):
            cert_no = ""

            if certificate_index < len(row) and row[certificate_index] is not None:
                cert_no = str(row[certificate_index]).strip()

            records.append({
                "row_no": row_no,
                "certificate_no": cert_no
            })

        return records

    def find_header_row(self, rows):
        for index, row in enumerate(rows[:20]):
            if self.find_certificate_column(row) is not None:
                return index

        return None

    def normalize_header(self, value):
        if value is None:
            return ""

        return str(value).strip().lower().replace("_", " ")

    def find_certificate_column(self, headers):
        for index, header in enumerate(headers):
            normalized = self.normalize_header(header)

            if normalized in self.CERTIFICATE_COLUMNS:
                return index

        for index, header in enumerate(headers):
            normalized = self.normalize_header(header)

            if "certificate" in normalized and ("no" in normalized or "number" in normalized):
                return index

        return None

    def clean_certificate_no(self, value):
        if value is None:
            return ""

        value = str(value).strip()

        if value.endswith(".0"):
            value = value[:-2]

        value = value.replace(" ", "")
        value = value.replace("-", "")
        value = value.replace("/", "")

        return value

    def validate_records(self, records, batch_id=None):
        seen = set()

        valid = []
        invalid = []
        duplicate = []

        for item in records:
            cert_no = self.clean_certificate_no(
                item.get("certificate_no", "")
            )

            row_no = item.get("row_no", "")

            if not cert_no:
                invalid.append({
                    "row_no": row_no,
                    "certificate_no": cert_no,
                    "reason": "Blank Certificate No"
                })
                continue

            if not cert_no.isdigit():
                invalid.append({
                    "row_no": row_no,
                    "certificate_no": cert_no,
                    "reason": "Certificate No should be numeric"
                })
                continue

            if len(cert_no) < 8:
                invalid.append({
                    "row_no": row_no,
                    "certificate_no": cert_no,
                    "reason": "Certificate No too short"
                })
                continue

            if cert_no in seen:
                duplicate.append({
                    "row_no": row_no,
                    "certificate_no": cert_no,
                    "reason": "Duplicate in Excel"
                })
                continue

            seen.add(cert_no)

            if self.database and self.database.job_exists(cert_no, batch_id=batch_id):
                duplicate.append({
                    "row_no": row_no,
                    "certificate_no": cert_no,
                    "reason": "Already exists in Database"
                })
                continue

            valid.append({
                "row_no": row_no,
                "certificate_no": cert_no
            })

        return {
            "total": len(records),
            "valid": len(valid),
            "invalid": len(invalid),
            "duplicate": len(duplicate),
            "ready": len(valid),
            "valid_records": valid,
            "invalid_records": invalid,
            "duplicate_records": duplicate
        }

    def preview_text(self, validation_result, max_rows=20):
        lines = []

        lines.append("Excel Validation Summary")
        lines.append("-" * 40)
        lines.append(f"Total Records     : {validation_result['total']}")
        lines.append(f"Valid Records     : {validation_result['valid']}")
        lines.append(f"Invalid Records   : {validation_result['invalid']}")
        lines.append(f"Duplicate Records : {validation_result['duplicate']}")
        lines.append(f"Ready for Queue   : {validation_result['ready']}")
        lines.append("")

        if validation_result["valid_records"]:
            lines.append("Valid Certificate Numbers")
            lines.append("-" * 40)

            for item in validation_result["valid_records"][:max_rows]:
                lines.append(
                    f"Row {item['row_no']} : {item['certificate_no']}"
                )

            lines.append("")

        if validation_result["invalid_records"]:
            lines.append("Invalid Records")
            lines.append("-" * 40)

            for item in validation_result["invalid_records"][:max_rows]:
                lines.append(
                    f"Row {item['row_no']} : {item['certificate_no']} | {item['reason']}"
                )

            lines.append("")

        if validation_result["duplicate_records"]:
            lines.append("Duplicate Records")
            lines.append("-" * 40)

            for item in validation_result["duplicate_records"][:max_rows]:
                lines.append(
                    f"Row {item['row_no']} : {item['certificate_no']} | {item['reason']}"
                )

            lines.append("")

        return "\n".join(lines)

    def import_to_database(self, file_path, batch_name=None):
        records = self.read_file(file_path)
        validation = self.validate_records(records)

        if batch_name is None or not str(batch_name).strip():
            batch_name = Path(file_path).stem

        batch_id = self.database.create_batch(
            batch_name=batch_name,
            total_records=validation["ready"]
        )

        result = self.database.add_jobs(
            batch_id=batch_id,
            certificate_list=validation["valid_records"]
        )

        return {
            "batch_id": batch_id,
            "validation": validation,
            "inserted": result.get("inserted", 0),
            "skipped": result.get("skipped", 0)
        }