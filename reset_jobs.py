from core.database import DatabaseManager

db = DatabaseManager()

db.execute("""
UPDATE jobs
SET download_status='Pending',
    remarks=NULL
WHERE download_status='Failed'
""")

db.execute("""
UPDATE batches
SET status='Pending'
""")

db.close()

print("All failed jobs reset successfully.")