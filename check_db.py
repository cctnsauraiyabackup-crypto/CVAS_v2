import sqlite3

conn = sqlite3.connect("data/database.db")
cur = conn.cursor()

print("=== TABLES ===")
print(cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())