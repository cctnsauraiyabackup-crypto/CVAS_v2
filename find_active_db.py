from pathlib import Path
import sqlite3


ROOT = Path(r"D:\CVAS_v2")

patterns = [
    "*.db",
    "*.sqlite",
    "*.sqlite3",
]


for pattern in patterns:
    for db_path in ROOT.rglob(pattern):
        try:
            connection = sqlite3.connect(str(db_path))
            cursor = connection.cursor()

            tables = cursor.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                ORDER BY name
                """
            ).fetchall()

            table_names = [
                row[0]
                for row in tables
            ]

            print()
            print("=" * 70)
            print(f"FILE: {db_path}")
            print(f"SIZE: {db_path.stat().st_size} bytes")
            print(f"TABLES: {table_names}")

            if "jobs" in table_names:
                count = cursor.execute(
                    "SELECT COUNT(*) FROM jobs"
                ).fetchone()[0]

                print(f"JOBS COUNT: {count}")
                print(">>> THIS DATABASE CONTAINS JOBS <<<")

            connection.close()

        except Exception as error:
            print()
            print(f"ERROR: {db_path}")
            print(error)