"""Simple SQLite database backup.

Usage:
    python backup.py
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime

from app.config import settings


def main() -> None:
    url = settings.database_url
    if not url.startswith("sqlite:///"):
        print("This helper only supports SQLite. For PostgreSQL use pg_dump.")
        return
    db_path = url.replace("sqlite:///", "", 1)
    if not os.path.exists(db_path):
        print(f"DB file not found: {db_path}")
        return
    os.makedirs("backups", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = os.path.join("backups", f"bot_shop_{ts}.db")
    shutil.copy2(db_path, dst)
    print(f"Backup saved to {dst}")


if __name__ == "__main__":
    main()

