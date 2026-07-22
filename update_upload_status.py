import sqlite3
from datetime import datetime

DB = r"D:\CVAS_v2\database\cvas.db"

CERTIFICATE_NO = "319062633483"

conn = sqlite3.connect(DB)
cur = conn.cursor()

cur.execute(
    """
    UPDATE jobs
       SET upload_status = ?,
           remarks = ?,
           updated_at = ?
     WHERE certificate_no = ?
    """,
    (
        "Completed",
        "Portal upload verified",
        datetime.now().isoformat(timespec="seconds"),
        CERTIFICATE_NO,
    ),
)

conn.commit()

print("Rows Updated:", cur.rowcount)

row = cur.execute(
    """
    SELECT certificate_no,
           sign_status,
           upload_status,
           remarks,
           updated_at
      FROM jobs
     WHERE certificate_no = ?
     ORDER BY id DESC
     LIMIT 1
    """,
    (CERTIFICATE_NO,),
).fetchone()

print(row)

conn.close()