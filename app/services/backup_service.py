"""Telegram-based database backup.

Strategy:
  - Dump SQLite DB to a temp file using sqlite3 online backup API
    (safe to run while bot is writing — no corruption risk).
  - Send the file as a Telegram document to the primary admin's DM
    (first id in ADMIN_IDS).
  - Telegram stores it free, indefinitely, accessible from any device.
  - On VPS failure: download the latest .db from your bot DM, scp to new
    VPS as /opt/bot_shop/bot_shop.db, then `systemctl start bot_shop`.
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone

from telegram import Bot
from telegram.error import TelegramError

from ..config import settings

log = logging.getLogger(__name__)


async def send_db_backup(bot: Bot, triggered_by: str = "scheduler") -> tuple[bool, str]:
    """Hot-copy the SQLite DB and DM it to the primary admin."""
    target = settings.primary_admin_id
    if not target:
        return False, "Không có admin nào trong ADMIN_IDS để gửi backup."

    db_url = settings.database_url
    if not db_url.startswith("sqlite:///"):
        return False, "Backup Telegram chỉ hỗ trợ SQLite. Dùng pg_dump cho PostgreSQL."

    db_path = db_url.replace("sqlite:///", "", 1)
    if not os.path.exists(db_path):
        return False, f"File DB không tồn tại: {db_path}"

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_filename = f"bot_shop_backup_{ts}.db"
    tmpdir = tempfile.mkdtemp(prefix="botshop_backup_")
    try:
        backup_path = os.path.join(tmpdir, backup_filename)

        # sqlite3 online backup — safe even while bot is running/writing
        src_conn = sqlite3.connect(db_path)
        dst_conn = sqlite3.connect(backup_path)
        src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()

        file_size_kb = os.path.getsize(backup_path) / 1024
        caption = (
            f"🗄 *Bot Shop DB Backup*\n"
            f"📅 {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M UTC')}\n"
            f"📦 Size: `{file_size_kb:.1f} KB`\n"
            f"🔖 Triggered by: `{triggered_by}`\n\n"
            f"_Lưu file này lại để khôi phục khi VPS sập._"
        )

        with open(backup_path, "rb") as f:
            await bot.send_document(
                chat_id=target,
                document=f,
                filename=backup_filename,
                caption=caption,
                parse_mode="Markdown",
            )

        log.info("DB backup DM-ed to admin %s. Size: %.1f KB", target, file_size_kb)
        return True, f"✅ Backup thành công ({file_size_kb:.1f} KB) → DM admin"

    except TelegramError as e:
        log.error("Telegram backup failed: %s", e)
        return False, f"❌ Gửi Telegram thất bại: {e}"
    except Exception as e:
        log.error("Backup error: %s", e)
        return False, f"❌ Lỗi: {e}"
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

