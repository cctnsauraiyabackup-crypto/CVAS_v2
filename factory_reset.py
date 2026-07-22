import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(r"D:\CVAS_v2")
DATABASE_PATH = PROJECT_ROOT / "database" / "cvas.db"

# केवल इन folders की files हटेंगी
RESET_FOLDERS = [
    PROJECT_ROOT / "data" / "reports",
    PROJECT_ROOT / "data" / "downloads",
    PROJECT_ROOT / "downloads",
    PROJECT_ROOT / "logs",
    PROJECT_ROOT / "data" / "logs",
]

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

BACKUP_ROOT = Path(
    rf"D:\CVAS_v2_FACTORY_BACKUP_{timestamp}"
)


def clear_folder(folder: Path) -> int:
    """Folder को रखकर उसके अंदर का content हटाता है."""

    if not folder.exists():
        return 0

    deleted = 0

    for item in folder.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()

        deleted += 1

    return deleted


def copy_folder_if_exists(
    source: Path,
    destination: Path
) -> None:
    if not source.exists():
        return

    shutil.copytree(
        source,
        destination,
        dirs_exist_ok=True
    )


print("=" * 70)
print("CVAS v2 FULL FACTORY RESET")
print("=" * 70)

print(f"\nDatabase:\n{DATABASE_PATH}")

print("\nFolders that will be cleared:")

for folder in RESET_FOLDERS:
    print(f"- {folder}")

print(f"\nAutomatic backup will be created at:\n{BACKUP_ROOT}")

confirmation = input(
    "\nFull reset के लिए exactly RESET-CVAS लिखें: "
).strip()

if confirmation != "RESET-CVAS":
    print("\nReset cancelled. कोई data delete नहीं किया गया।")
    raise SystemExit(0)


# =====================================================
# 1. Backup
# =====================================================

BACKUP_ROOT.mkdir(
    parents=True,
    exist_ok=True
)

if DATABASE_PATH.exists():
    database_backup = (
        BACKUP_ROOT
        / "database"
        / "cvas.db"
    )

    database_backup.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    shutil.copy2(
        DATABASE_PATH,
        database_backup
    )

for folder in RESET_FOLDERS:
    if not folder.exists():
        continue

    try:
        relative_path = folder.relative_to(
            PROJECT_ROOT
        )
    except ValueError:
        continue

    copy_folder_if_exists(
        folder,
        BACKUP_ROOT / relative_path
    )

print("\nBackup completed successfully.")


# =====================================================
# 2. Reset database
# =====================================================

if not DATABASE_PATH.exists():
    raise FileNotFoundError(
        f"Database not found: {DATABASE_PATH}"
    )

connection = sqlite3.connect(
    str(DATABASE_PATH)
)

try:
    cursor = connection.cursor()

    cursor.execute("DELETE FROM jobs")
    jobs_deleted = cursor.rowcount

    cursor.execute("DELETE FROM batches")
    batches_deleted = cursor.rowcount

    # Auto-increment IDs fresh start
    cursor.execute(
        """
        DELETE FROM sqlite_sequence
        WHERE name IN ('jobs', 'batches')
        """
    )

    connection.commit()

    cursor.execute("VACUUM")

finally:
    connection.close()


# =====================================================
# 3. Clear files/folders
# =====================================================

deleted_items = 0

for folder in RESET_FOLDERS:
    deleted_items += clear_folder(
        folder
    )

    # Folder वापस बना दें
    folder.mkdir(
        parents=True,
        exist_ok=True
    )


print("\n" + "=" * 70)
print("FACTORY RESET COMPLETED")
print("=" * 70)

print(f"Jobs deleted: {jobs_deleted}")
print(f"Batches deleted: {batches_deleted}")
print(f"File/folder items deleted: {deleted_items}")
print(f"Backup location: {BACKUP_ROOT}")
print("\nअब CVAS app दोबारा start करें।")