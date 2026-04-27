#!/bin/bash
# backup_cron.sh — Backup SQLite DB hàng ngày
# Cài cron: crontab -e
#   0 3 * * * /opt/bot_shop/backup_cron.sh >> /var/log/bot_shop_backup.log 2>&1
#
# Lưu ý: Bot cũng tự backup qua PTB JobQueue lúc 3:00 UTC nếu BACKUP_CHANNEL_ID được set.
# Script này là lớp dự phòng thứ 2, lưu local + gửi qua curl.

set -e

# Load .env
set -a; source /opt/bot_shop/.env; set +a

BACKUP_DIR="/opt/bot_shop/backups"
DB_FILE="/opt/bot_shop/bot_shop.db"
MAX_BACKUPS=30

mkdir -p "$BACKUP_DIR"

if [ ! -f "$DB_FILE" ]; then
  echo "$(date) — DB not found, skip."
  exit 0
fi

TS=$(date +%Y%m%d_%H%M%S)
DEST="$BACKUP_DIR/bot_shop_$TS.db"

# sqlite3 online backup — safe khi bot đang chạy
sqlite3 "$DB_FILE" ".backup '$DEST'"
SIZE=$(du -sh "$DEST" | cut -f1)
echo "$(date) — Local backup saved: $DEST ($SIZE)"

# Gửi lên Telegram channel (nếu BACKUP_CHANNEL_ID và BOT_TOKEN đã set)
if [ -n "$BACKUP_CHANNEL_ID" ] && [ -n "$BOT_TOKEN" ]; then
  CAPTION="🗄 *Cron Backup*%0A📅 $(date '+%d/%m/%Y %H:%M UTC')%0A📦 Size: $SIZE%0A🔖 via: backup_cron.sh"
  HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
    -F "chat_id=$BACKUP_CHANNEL_ID" \
    -F "document=@$DEST;filename=bot_shop_$TS.db" \
    -F "caption=$CAPTION" \
    -F "parse_mode=Markdown" \
    "https://api.telegram.org/bot$BOT_TOKEN/sendDocument")
  if [ "$HTTP_CODE" = "200" ]; then
    echo "$(date) — Telegram upload OK (HTTP $HTTP_CODE)"
  else
    echo "$(date) — Telegram upload FAILED (HTTP $HTTP_CODE)" >&2
  fi
else
  echo "$(date) — BOT_TOKEN/BACKUP_CHANNEL_ID not set, skipping Telegram upload."
fi

# Xóa backup local cũ nếu vượt MAX_BACKUPS
ls -t "$BACKUP_DIR"/bot_shop_*.db | tail -n +$((MAX_BACKUPS + 1)) | xargs -r rm -f
COUNT=$(ls "$BACKUP_DIR"/bot_shop_*.db 2>/dev/null | wc -l)
echo "$(date) — Local backups kept: $COUNT / $MAX_BACKUPS"

