from core.database import DatabaseManager

db = DatabaseManager()

db.execute("""
UPDATE jobs
SET
    download_status='Pending',
    pdf_name=NULL,
    pdf_path=NULL,
    remarks=NULL
WHERE download_status='Completed'
""")

try:
    db.execute("""
    UPDATE batches
    SET
        downloaded=0,
        status='Pending'
    """)
except Exception:
    # अगर batches table में downloaded column नहीं है
    db.execute("""
    UPDATE batches
    SET
        status='Pending'
    """)

db.close()

print("All completed jobs reset to Pending.")