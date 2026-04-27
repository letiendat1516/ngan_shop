#!/bin/bash
# deploy.sh — Chạy 1 lần để setup bot trên VPS Ubuntu/Debian mới
# Usage: bash deploy.sh
set -e

echo "=== [1/6] Cập nhật hệ thống ==="
apt update && apt install -y python3 python3-pip python3-venv git sqlite3

echo "=== [2/6] Tạo user riêng cho bot (bảo mật) ==="
id -u botshop &>/dev/null || useradd -m -s /bin/bash botshop

echo "=== [3/6] Copy code vào /opt/bot_shop ==="
mkdir -p /opt/bot_shop
cp -r . /opt/bot_shop/
chown -R botshop:botshop /opt/bot_shop

echo "=== [4/6] Tạo virtualenv và cài dependencies ==="
sudo -u botshop bash -c "
  cd /opt/bot_shop
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
"

echo "=== [5/6] Tạo file .env nếu chưa có ==="
if [ ! -f /opt/bot_shop/.env ]; then
  cp /opt/bot_shop/.env.example /opt/bot_shop/.env
  chown botshop:botshop /opt/bot_shop/.env
  chmod 600 /opt/bot_shop/.env
  echo ""
  echo "⚠️  Chưa có file .env! Hãy điền thông tin vào:"
  echo "    nano /opt/bot_shop/.env"
  echo "Sau đó chạy: systemctl start bot_shop"
fi

echo "=== [6/6] Cài systemd service ==="
cp /opt/bot_shop/bot_shop.service /etc/systemd/system/bot_shop.service
systemctl daemon-reload
systemctl enable bot_shop

echo ""
echo "✅ Deploy xong!"
echo "   Điền .env:      nano /opt/bot_shop/.env"
echo "   Chạy bot:       systemctl start bot_shop"
echo "   Xem log:        journalctl -u bot_shop -f"
echo "   Seed dữ liệu:   sudo -u botshop /opt/bot_shop/.venv/bin/python /opt/bot_shop/seed.py"

