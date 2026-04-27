# Bot Shop - Telegram bán sản phẩm số hợp pháp

MVP Telegram Bot bán **sản phẩm số / tài khoản hợp pháp** mà bạn có quyền phân phối.
Code Python, chia module, dùng SQLite (đổi sang PostgreSQL chỉ cần sửa `DATABASE_URL`).

> ⚠️ **Lưu ý pháp lý:** Bot này chỉ phục vụ phân phối sản phẩm/tài khoản mà bạn có
> quyền sở hữu hoặc được ủy quyền bán. **Không** sử dụng cho tài khoản đánh cắp,
> account leak, credential stuffing, hoặc bất kỳ hoạt động bypass nền tảng nào.

## Tính năng MVP

### Người dùng
- `/start` mở menu inline: Xem sản phẩm, Số dư, Nạp tiền, Lịch sử đơn, Hỗ trợ.
- Xem danh sách sản phẩm (chỉ hiển thị sản phẩm `is_active=True`).
- Mua hàng: nhập số lượng → xác nhận đơn → chọn thanh toán (số dư hoặc CK).
- Thanh toán bằng số dư: trừ balance + giao hàng tự động trong 1 transaction.
- Thanh toán CK: bot sinh nội dung CK duy nhất `DH{order_id}_{tg_user_id}`,
  đơn ở trạng thái `pending` cho đến khi admin xác nhận.
- Nạp tiền: bot hiện thông tin ngân hàng + mã `NAP{user_id}_{timestamp}`.
- Lịch sử đơn hàng.

### Admin (chỉ user trong `ADMIN_IDS`)
- `/admin` → menu admin: thêm/xem/sửa/xóa sản phẩm, bật-tắt, đổi giá, đổi
  giới hạn mua, thêm stock, xem đơn, xem user.
- `/add_balance <tg_user_id> <amount>` – cộng số dư + ghi log.
- `/remove_balance <tg_user_id> <amount>` – trừ số dư + ghi log.
- `/orders` – 30 đơn gần nhất.
- `/order <id>` – chi tiết 1 đơn.
- `/confirm_order <id>` – xác nhận đơn CK (giao hàng + đổi sang `delivered`).
- `/cancel_order <id>` – hủy đơn `pending`.

## Cấu trúc thư mục

```
bot_shop/
├── main.py                  # entry point
├── seed.py                  # seed dữ liệu mẫu
├── backup.py                # backup SQLite -> ./backups/
├── requirements.txt
├── .env.example
└── app/
    ├── config.py            # đọc .env
    ├── database.py          # SQLAlchemy engine/session/init_db
    ├── models.py            # ORM models (users, products, orders, ...)
    ├── keyboards.py         # inline keyboard builders
    ├── utils.py             # helpers (is_admin, fmt_money, parse)
    ├── bot.py               # build Application, đăng ký handlers
    ├── handlers/
    │   ├── user.py          # menu, mua, nạp, lịch sử
    │   ├── admin.py         # admin panel + commands
    │   └── dispatcher.py    # text dispatcher cho các wizard
    └── services/
        ├── user_service.py
        ├── product_service.py
        ├── order_service.py # transactional purchase logic
        └── balance_service.py
```

## Cài đặt & chạy

### 1. Tạo bot Telegram
1. Mở [@BotFather](https://t.me/BotFather), gõ `/newbot`, đặt tên & username.
2. Lưu lại token được cấp.
3. Lấy `telegram_id` của bạn (admin) bằng [@userinfobot](https://t.me/userinfobot).

### 2. Chuẩn bị môi trường

```powershell
# Windows PowerShell
cd C:\Users\<you>\IdeaProjects\bot_shop
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Cấu hình `.env`

```powershell
Copy-Item .env.example .env
notepad .env
```

Điền:
- `BOT_TOKEN` – token vừa lấy từ BotFather.
- `ADMIN_IDS` – danh sách telegram_id admin, ngăn cách dấu phẩy.
- `BANK_NAME`, `BANK_ACCOUNT_NUMBER`, `BANK_ACCOUNT_HOLDER` – TT chuyển khoản.
- `SUPPORT_CONTACT` – username hỗ trợ (ví dụ `@your_support`).
- `DATABASE_URL` – mặc định `sqlite:///bot_shop.db`. Đổi thành
  `postgresql+psycopg://user:pass@host:5432/dbname` nếu dùng Postgres
  (cần `pip install psycopg[binary]`).

### 4. Chạy migration & seed (tuỳ chọn)

```powershell
python seed.py        # tự gọi init_db() rồi tạo 2 sản phẩm mẫu
```

> Bot khi khởi động cũng tự gọi `init_db()` (idempotent, chỉ tạo bảng còn thiếu).

### 5. Chạy bot

```powershell
python main.py
```

Mở Telegram, chat với bot và gõ `/start`.

### 6. Backup

```powershell
python backup.py
# -> backups/bot_shop_YYYYMMDD_HHMMSS.db
```

Nên đặt scheduled task / cron để chạy định kỳ.

## Luồng nghiệp vụ quan trọng

### Mua hàng bằng số dư (atomic)
1. `create_pending_order` validate quantity, max-per-order, stock.
2. `pay_with_balance` mở 1 DB transaction:
   - `deduct_balance` (kèm log `balance_transactions`).
   - `_claim_items`: SELECT các `product_items` đang `available`, sau đó
     `UPDATE ... WHERE status='available'` có điều kiện. Nếu `rowcount`
     không khớp → rollback (chống race condition giữa 2 user mua cùng lúc).
   - Tạo `order_items`, giảm `stock_count`, đổi order `status=delivered`.
   - Commit.
3. Bot gửi nội dung sản phẩm cho user. Item đã `sold` không bao giờ giao lại.

### Thanh toán chuyển khoản
- Đơn lưu `bank_code = DH{order_id}_{telegram_id}`.
- Status `pending` cho đến khi admin gõ `/confirm_order <id>`.
- Khi confirm: cũng dùng `_claim_items` atomic giống flow balance.

## Bảo mật

- Tất cả handler admin được bọc decorator `@admin_only` kiểm tra theo
  `ADMIN_IDS` trong `.env`.
- Bot **không log** token. Logger để mức INFO, lib `httpx` ở mức WARNING.
- Validate input: số lượng, số tiền, ID đều qua `safe_int` / `safe_decimal`.
- Soft delete sản phẩm để không phá vỡ dữ liệu đơn hàng cũ.
- File `.db`, `.env`, `backups/` đã có trong `.gitignore`.
- Nếu deploy production: nên chạy bot dưới user riêng, đặt file `.env`
  `chmod 600`, và backup DB thường xuyên.

## Deploy lên VPS Linux (Ubuntu / Debian)

### Yêu cầu tối thiểu
| Thành phần | Tối thiểu | Ghi chú |
|---|---|---|
| CPU | 1 core | Bot dùng <1% lúc idle |
| RAM | 512 MB | Thực tế ~50–80 MB |
| Disk | 5 GB | Code + venv + DB sqlite |
| OS | Ubuntu 20.04+ / Debian 11+ | |

### Bước 1 — Upload code lên VPS
```bash
# Từ máy Windows, dùng scp hoặc git
scp -r C:\Users\utube\IdeaProjects\bot_shop root@<VPS_IP>:/tmp/bot_shop

# Hoặc dùng git (khuyến nghị)
# Trên VPS:
git clone https://github.com/<you>/bot_shop.git /tmp/bot_shop
```

### Bước 2 — Chạy script deploy (1 lần duy nhất)
```bash
cd /tmp/bot_shop
bash deploy.sh
```
Script tự động:
- Cài Python, sqlite3
- Tạo user `botshop` riêng biệt (bảo mật)
- Copy code vào `/opt/bot_shop`
- Tạo virtualenv + cài dependencies
- Đăng ký `systemd` service tự restart khi crash

### Bước 3 — Điền .env
```bash
nano /opt/bot_shop/.env
# Điền BOT_TOKEN, ADMIN_IDS, thông tin ngân hàng...
chmod 600 /opt/bot_shop/.env
```

### Bước 4 — Seed và chạy bot
```bash
# Seed dữ liệu mẫu (tùy chọn)
sudo -u botshop /opt/bot_shop/.venv/bin/python /opt/bot_shop/seed.py

# Khởi động bot
sudo systemctl start bot_shop

# Xem log realtime
sudo journalctl -u bot_shop -f
```

### Quản lý bot hàng ngày
```bash
sudo systemctl start bot_shop      # khởi động
sudo systemctl stop bot_shop       # dừng
sudo systemctl restart bot_shop    # restart (sau khi sửa code)
sudo systemctl status bot_shop     # xem trạng thái

sudo journalctl -u bot_shop -f          # log realtime
sudo journalctl -u bot_shop -n 100      # 100 dòng log gần nhất
sudo journalctl -u bot_shop --since "1h ago"  # log 1 giờ qua
```

### Cài backup tự động hàng ngày lúc 3:00 AM
```bash
chmod +x /opt/bot_shop/backup_cron.sh
crontab -e
# Thêm dòng sau:
0 3 * * * /opt/bot_shop/backup_cron.sh >> /var/log/bot_shop_backup.log 2>&1
```
Backup được lưu tại `/opt/bot_shop/backups/`, giữ tối đa 30 bản.

### Update code mới lên VPS
```bash
cd /opt/bot_shop
git pull                           # nếu dùng git
sudo systemctl restart bot_shop   # áp dụng code mới
sudo journalctl -u bot_shop -f    # kiểm tra log
```

 (sau MVP)

- **Webhook ngân hàng tự động**: tích hợp Casso / Sepay → thay `/confirm_order`
  bằng cron / webhook đối soát theo `bank_code`.
- **Mã giảm giá** (`coupons` table: code, percent/amount, max_uses, expires_at).
- **Affiliate**: thêm `referrer_id` ở `users`, chia hoa hồng vào balance.
- **Thống kê doanh thu**: dashboard `/stats` theo ngày/tuần/tháng.
- **Xuất Excel** đơn hàng (`openpyxl`).
- **Dashboard web admin**: FastAPI + HTMX hoặc Next.js, share DB với bot.
- **Webhook mode**: thay `run_polling` bằng `run_webhook` khi deploy.
- **Rate limiting** chống spam (vd. `aiolimiter` hoặc throttling theo user).
- **Audit log**: bảng riêng cho mọi thao tác admin.

