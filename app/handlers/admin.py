"""Admin command + callback handlers.

Security:
- Every admin entry-point checks settings.admin_ids based on Telegram user id.
- Free-text wizard inputs are routed via context.user_data["state"].
"""
from __future__ import annotations

import logging
from decimal import Decimal
from functools import wraps

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from .. import keyboards
from ..config import settings
from ..database import get_session
from ..models import Order, User
from ..services import balance_service, category_service, order_service, product_service, user_service
from ..services.backup_service import send_db_backup
from ..utils import fmt_money, is_admin, safe_decimal, safe_int

log = logging.getLogger(__name__)


async def safe_edit(query, text, **kwargs):
    """Edit message text, silently ignore 'message is not modified' errors."""
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if "message is not modified" in str(e).lower():
            pass  # Already showing same content, not an error
        else:
            raise


def admin_only(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or not is_admin(user.id):
            if update.callback_query:
                await update.callback_query.answer(
                    "⛔ Bạn không có quyền thực hiện thao tác này.", show_alert=True
                )
            elif update.message:
                await update.message.reply_text(
                    "⛔ Lệnh này chỉ dành cho quản trị viên.\n"
                    "Nếu bạn cần hỗ trợ, vui lòng liên hệ shop."
                )
            # Log unauthorized attempt (without exposing sensitive data)
            uid = user.id if user else "unknown"
            uname = f"@{user.username}" if user and user.username else str(uid)
            log.warning("Unauthorized admin access attempt by %s (%s) → %s",
                        uname, uid, func.__name__)
            return
        return await func(update, context)
    return wrapper


# ---------- /admin entry ----------

@admin_only
async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    await update.message.reply_text(
        "🛠 *Admin panel*", parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.admin_menu(),
    )


# ---------- Admin menu callback ----------

@admin_only
async def on_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    action = query.data.split(":", 1)[1]

    if action == "close":
        try:
            await query.message.delete()
        except Exception:
            await safe_edit(query, "✅ Đã đóng.", reply_markup=None)
        return
    if action == "menu":
        context.user_data.clear()
        await safe_edit(query, "🛠 *Admin panel*",
                        parse_mode=ParseMode.MARKDOWN,
                        reply_markup=keyboards.admin_menu())
        return
    if action == "cancel_wizard":
        context.user_data.clear()
        await safe_edit(query, "🛠 *Admin panel* — đã hủy thao tác.",
                        parse_mode=ParseMode.MARKDOWN,
                        reply_markup=keyboards.admin_menu())
        return
    if action == "add_product":
        context.user_data.clear()
        context.user_data["state"] = "addp:name"
        context.user_data["new_product"] = {}
        await safe_edit(query, "➕ Nhập *tên sản phẩm*:",
                        parse_mode=ParseMode.MARKDOWN,
                        reply_markup=keyboards.cancel_wizard_kb())
        return
    if action == "list_products":
        await _list_products_admin(query)
        return
    if action == "list_orders":
        await _list_orders_admin(query)
        return
    if action == "list_users":
        await _list_users_admin(query)
        return
    if action == "list_categories":
        await _list_categories_admin(query)
        return
    if action == "help":
        await safe_edit(query, ADMIN_HELP_TEXT,
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=keyboards.admin_menu(),
        )
        return


ADMIN_HELP_TEXT = (
    "📖 *Danh sách lệnh Admin*\n\n"
    "*Quản lý số dư:*\n"
    "`/add_balance <tg_id> <số tiền>` — Cộng tiền cho user\n"
    "`/remove_balance <tg_id> <số tiền>` — Trừ tiền của user\n\n"
    "*Quản lý đơn hàng:*\n"
    "`/orders` — Xem 30 đơn gần nhất\n"
    "`/order <order_id>` — Chi tiết 1 đơn\n"
    "`/confirm_order <order_id>` — Xác nhận đơn CK & giao hàng\n"
    "`/cancel_order <order_id>` — Hủy đơn pending\n\n"
    "*Backup DB:*\n"
    "`/backup` — Backup DB lên DM admin ngay\n"
    "_\\(Auto backup 03:00 UTC mỗi ngày\\)_\n\n"
    "*Auto thanh toán:*\n"
    f"_API check ngân hàng poll mỗi {settings.bank_poll_interval}s — tự cộng số dư khi user nạp đúng nội dung NAP\\<tg\\_id\\>, tự giao hàng khi user thanh toán đúng nội dung DH\\<order\\_id\\>_\n\n"
    "*Khác:*\n"
    "`/admin` — Mở Admin Panel này\n"
    "`/help` — Trợ giúp tổng quát"
)


async def _list_products_admin(query) -> None:
    with get_session() as db:
        products = product_service.list_all_products(db)
    if not products:
        await safe_edit(query, "Chưa có sản phẩm.", reply_markup=keyboards.admin_menu())
        return
    rows = []
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    for p in products:
        flag = "🟢" if p.is_active else "🔴"
        rows.append([InlineKeyboardButton(
            f"{flag} #{p.id} {p.name} • {int(p.price):,}đ • kho {p.stock_count}",
            callback_data=f"adminp:view:{p.id}",
        )])
    rows.append([InlineKeyboardButton("⬅️ Admin menu", callback_data="admin:menu")])
    await safe_edit(query, "📦 Sản phẩm:", reply_markup=InlineKeyboardMarkup(rows))


async def _list_orders_admin(query) -> None:
    with get_session() as db:
        orders = order_service.list_recent_orders(db, limit=20)
    if not orders:
        await safe_edit(query, "Chưa có đơn.", reply_markup=keyboards.admin_menu())
        return
    pending = sum(1 for o in orders if o.status == "pending")
    header = f"📑 *Đơn hàng gần nhất* ({len(orders)} đơn"
    if pending:
        header += f", 🟡 {pending} chờ xác nhận"
    header += "):"
    await safe_edit(query, 
        header,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.admin_orders_kb(orders),
    )


async def _list_users_admin(query) -> None:
    with get_session() as db:
        users = db.query(User).order_by(User.id.desc()).limit(20).all()
    if not users:
        await safe_edit(query, "Chưa có user.", reply_markup=keyboards.admin_menu())
        return
    header = f"👥 *Users (20 mới nhất)* — bấm vào user để quản lý:"
    await safe_edit(query, header, parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboards.admin_users_list_kb(users))


async def _list_categories_admin(query) -> None:
    with get_session() as db:
        cats = category_service.list_categories(db)
        counts = category_service.count_active_products_per_category(db)
    if not cats:
        await safe_edit(query, 
            "🏷 *Danh mục*\n\n_Chưa có danh mục nào._",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.admin_categories_kb([]),
        )
        return
    lines = ["🏷 *Danh mục:*\n"]
    for c in cats:
        lines.append(f"#{c.id} *{c.name}* — {counts.get(c.id, 0)} SP đang bán")
    uncat = counts.get(None, 0)
    if uncat:
        lines.append(f"\n📦 *Khác* (chưa gán) — {uncat} SP")
    await safe_edit(query, 
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.admin_categories_kb(cats),
    )


# ---------- Category admin callbacks ----------

@admin_only
async def on_admin_category_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """admincat:<action>[:<cid>]"""
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if len(parts) < 2:
        return
    action = parts[1]

    if action == "add":
        context.user_data.clear()
        context.user_data["state"] = "addcat:name"
        await query.message.reply_text("➕ Nhập *tên danh mục mới*:", parse_mode=ParseMode.MARKDOWN,
                                       reply_markup=keyboards.cancel_wizard_kb())
        return

    if len(parts) < 3:
        return
    cid = safe_int(parts[2])
    if cid is None:
        return

    with get_session() as db:
        cat = category_service.get_category(db, cid)
        if not cat:
            await safe_edit(query, "Không tìm thấy danh mục.", reply_markup=keyboards.admin_menu())
            return
        if action == "view":
            counts = category_service.count_active_products_per_category(db)
            cnt = counts.get(cat.id, 0)
            text = (
                f"🏷 *#{cat.id} {cat.name}*\n\n"
                f"Số sản phẩm đang bán: *{cnt}*\n"
                f"Sort order: {cat.sort_order}"
            )
            await safe_edit(query, 
                text, parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_category_detail_kb(cat),
            )
            return
        if action == "rename":
            context.user_data.clear()
            context.user_data["state"] = f"renamecat:{cat.id}"
            await query.message.reply_text(f"Nhập tên mới cho danh mục *{cat.name}*:",
                                           parse_mode=ParseMode.MARKDOWN,
                                           reply_markup=keyboards.cancel_wizard_kb())
            return
        if action == "delete":
            cat_name = cat.name
            category_service.delete_category(db, cat)
            await safe_edit(query, 
                f"🗑 Đã xóa danh mục *{cat_name}*. Các sản phẩm liên quan đã chuyển sang 'Khác'.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_menu(),
            )
            return


# ---------- Admin User CRUD callbacks ----------

@admin_only
async def on_admin_user_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """adminuser:<action>:<telegram_id>"""
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if len(parts) < 3:
        return
    action = parts[1]
    tg_id = safe_int(parts[2])
    if tg_id is None:
        return

    with get_session() as db:
        user = user_service.get_user_by_telegram(db, tg_id)
        if not user:
            await safe_edit(query, "Không tìm thấy user.", reply_markup=keyboards.admin_menu())
            return

        if action == "view":
            await _render_user_detail(query, user)
            return

        if action == "ban":
            user_service.set_banned(db, user, True)
            await query.answer("🚫 Đã ban user.")
            db.refresh(user)
            await _render_user_detail(query, user)
            return

        if action == "unban":
            user_service.set_banned(db, user, False)
            await query.answer("✅ Đã bỏ ban.")
            db.refresh(user)
            await _render_user_detail(query, user)
            return

        if action == "orders":
            orders = order_service.list_user_orders(db, user, limit=15)
            if not orders:
                await query.answer("User chưa có đơn hàng nào.", show_alert=True)
                return
            lines = [f"📜 *Đơn hàng của tg:{user.telegram_id}* (15 gần nhất):\n"]
            for o in orders:
                lines.append(
                    f"#{o.id} • SL{o.quantity} • {fmt_money(o.total_amount)} • "
                    f"{o.payment_method} • _{o.status}_"
                )
            await safe_edit(
                query, "\n".join(lines), parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_user_detail_kb(user),
            )
            return

        if action in ("add_bal", "sub_bal"):
            context.user_data.clear()
            context.user_data["state"] = f"{action}:{user.telegram_id}"
            verb = "cộng vào" if action == "add_bal" else "trừ khỏi"
            await query.message.reply_text(
                f"💰 Nhập số tiền muốn *{verb}* tài khoản tg:`{user.telegram_id}`:\n"
                f"_(Số dư hiện tại: {fmt_money(user.balance)})_",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.cancel_wizard_kb(),
            )
            return


async def _render_user_detail(query, user) -> None:
    ban_text = "🚫 BANNED" if user.is_banned else "✅ Active"
    text = (
        f"👤 *User #{user.id}*\n\n"
        f"• Telegram ID: `{user.telegram_id}`\n"
        f"• Username: @{user.username or '-'}\n"
        f"• Số dư: *{fmt_money(user.balance)}*\n"
        f"• Trạng thái: {ban_text}\n"
        f"• Ngôn ngữ: `{user.language}`\n"
        f"• Tạo lúc: {user.created_at.strftime('%Y-%m-%d %H:%M')}"
    )
    await safe_edit(
        query, text, parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.admin_user_detail_kb(user),
    )


async def handle_admin_user_balance_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Free-text input handler for add_bal:<tg_id> / sub_bal:<tg_id> states."""
    state: str = context.user_data.get("state", "")
    if not (state.startswith("add_bal:") or state.startswith("sub_bal:")):
        return
    action, tg_id_str = state.split(":", 1)
    tg_id = safe_int(tg_id_str)
    amount = safe_decimal((update.message.text or "").strip())
    if not tg_id or amount is None or amount <= 0:
        await update.message.reply_text("❌ Số tiền không hợp lệ. Nhập lại số dương:")
        return

    with get_session() as db:
        user = user_service.get_user_by_telegram(db, tg_id)
        if not user:
            await update.message.reply_text("Không tìm thấy user.", reply_markup=keyboards.admin_menu())
            context.user_data.clear()
            return
        if action == "add_bal":
            balance_service.add_balance(db, user, amount, type_="admin_add",
                                        note=f"Admin {update.effective_user.id}")
            verb = "✅ Cộng"
        else:
            try:
                balance_service.remove_balance(db, user, amount, type_="admin_remove",
                                               note=f"Admin {update.effective_user.id}")
                verb = "✅ Trừ"
            except Exception as e:
                await update.message.reply_text(f"❌ {e}", reply_markup=keyboards.admin_menu())
                context.user_data.clear()
                return
        db.refresh(user)
        await update.message.reply_text(
            f"{verb} *{fmt_money(amount)}* "
            f"{'vào' if action == 'add_bal' else 'khỏi'} tg:`{user.telegram_id}`.\n"
            f"Số dư mới: *{fmt_money(user.balance)}*",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.admin_menu(),
        )

        # Notify the user about the balance change
        try:
            from ..i18n import t as _t
            lang = user.language or "vi"
            if action == "add_bal":
                msg = _t("deposit.received", lang,
                         amount=fmt_money(amount), balance=fmt_money(user.balance))
            else:
                msg = (f"⚠️ Admin trừ *{fmt_money(amount)}* khỏi số dư của bạn.\n"
                       f"Số dư mới: *{fmt_money(user.balance)}*")
            await update.get_bot().send_message(
                chat_id=user.telegram_id, text=msg, parse_mode=ParseMode.MARKDOWN
            )
        except Exception as e:
            log.warning("Failed to notify user %s: %s", user.telegram_id, e)
    context.user_data.clear()


# ---------- Per-order admin actions (inline buttons) ----------

def _order_detail_text(order, user=None, product=None) -> str:
    method_icon = "🏦" if order.payment_method == "bank_transfer" else "💳"
    status_icon = {"pending": "🟡", "delivered": "✅", "cancelled": "❌"}.get(order.status, "⚪")
    lines = [
        f"{status_icon} *Đơn #DH{order.id}*",
        f"",
        f"👤 User: `{user.telegram_id}` @{user.username or '-'}" if user else f"👤 user_id: {order.user_id}",
        f"📦 SP: *{product.name}*" if product else f"📦 product_id: {order.product_id}",
        f"🔢 Số lượng: {order.quantity}",
        f"💰 Tổng tiền: *{fmt_money(order.total_amount)}*",
        f"{method_icon} Thanh toán: {order.payment_method}",
        f"📋 Trạng thái: *{order.status}*",
        f"🔑 Mã CK: `{order.bank_code}`" if order.bank_code else "",
        f"🕐 Tạo lúc: {order.created_at.strftime('%d/%m/%Y %H:%M')}",
        f"✅ Thanh toán lúc: {order.paid_at.strftime('%d/%m/%Y %H:%M')}" if order.paid_at else "",
    ]
    return "\n".join(l for l in lines if l != "")


@admin_only
async def on_admin_order_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")          # adminorder:<action>:<oid>
    if len(parts) < 3:
        return
    action, oid_raw = parts[1], parts[2]
    oid = safe_int(oid_raw)
    if oid is None:
        return

    if action == "view":
        with get_session() as db:
            order = db.get(Order, oid)
            if not order:
                await safe_edit(query, "Không tìm thấy đơn.", reply_markup=keyboards.admin_menu())
                return
            user = db.get(User, order.user_id)
            from ..models import Product
            product = db.get(Product, order.product_id)
            text = _order_detail_text(order, user, product)
            kb = keyboards.admin_order_detail_kb(order)
        await safe_edit(query, text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
        return

    if action == "confirm":
        with get_session() as db:
            order = db.get(Order, oid)
            if not order:
                await query.answer("Không tìm thấy đơn.", show_alert=True)
                return
            try:
                order, contents = order_service.confirm_bank_payment(db, order)
            except order_service.OrderError as e:
                await query.answer(str(e), show_alert=True)
                return
            user = db.get(User, order.user_id)
            user_tg = user.telegram_id if user else None
            product = None
            from ..models import Product
            product = db.get(Product, order.product_id)
            text = _order_detail_text(order, user, product)
            kb = keyboards.admin_order_detail_kb(order)
        await safe_edit(query, 
            f"✅ *Đã xác nhận & giao đơn #DH{oid}*\n\n" + text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=kb,
        )
        # Notify user
        if user_tg:
            body = "\n".join(f"`{c}`" for c in contents)
            try:
                await context.bot.send_message(
                    user_tg,
                    f"✅ Đơn *#DH{oid}* đã được xác nhận\\.\n\nSản phẩm của bạn:\n{body}",
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            except Exception as e:
                log.warning("Cannot notify user %s: %s", user_tg, e)
        return

    if action == "cancel":
        with get_session() as db:
            order = db.get(Order, oid)
            if not order:
                await query.answer("Không tìm thấy đơn.", show_alert=True)
                return
            try:
                order_service.cancel_order(db, order)
            except order_service.OrderError as e:
                await query.answer(str(e), show_alert=True)
                return
            user = db.get(User, order.user_id)
            product = None
            from ..models import Product
            product = db.get(Product, order.product_id)
            text = _order_detail_text(order, user, product)
            kb = keyboards.admin_order_detail_kb(order)
        await safe_edit(query, 
            f"❌ *Đã hủy đơn #DH{oid}*\n\n" + text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=kb,
        )
        return


# ---------- Per-product admin actions ----------

@admin_only
async def on_admin_product_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    # adminp:<action>:<pid>[:<extra>]
    if len(parts) < 3:
        return
    action, pid_raw = parts[1], parts[2]
    extra = parts[3] if len(parts) >= 4 else None
    pid = safe_int(pid_raw)
    if pid is None:
        return

    with get_session() as db:
        product = product_service.get_product(db, pid)
        if not product:
            await safe_edit(query, "Không tìm thấy sản phẩm.", reply_markup=keyboards.admin_menu())
            return

        if action == "view":
            cat_name = product.category.name if product.category else "—"
            text = (
                f"#{product.id} *{product.name}*\n"
                f"{product.description or '_(no desc)_'}\n\n"
                f"💲 {fmt_money(product.price)} • kho {product.stock_count}\n"
                f"🏷 Danh mục: *{cat_name}*\n"
                f"Max/lần: {product.max_buy_quantity}\n"
                f"Active: {product.is_active} • Deleted: {product.is_deleted}"
            )
            await safe_edit(query, 
                text, parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_product_kb(product),
            )
            return
        if action == "toggle":
            product_service.toggle_active(db, product)
            await query.answer("Đã đổi trạng thái.")
            await _refresh(query, product.id)  # type: ignore
            return
        if action == "delete":
            product_service.soft_delete(db, product)
            await safe_edit(query, 
                f"🗑 Đã xóa (soft) sản phẩm #{product.id}.",
                reply_markup=keyboards.admin_menu(),
            )
            return
        if action == "pick_cat":
            cats = category_service.list_categories(db)
            if not cats:
                await query.answer("Chưa có danh mục nào. Tạo trong menu 🏷 Danh mục.", show_alert=True)
                return
            await safe_edit(query, 
                f"Chọn danh mục cho *{product.name}*:",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_pick_category_kb(cats, product.id),
            )
            return
        if action == "set_cat":
            new_cat: int | None = None if extra == "none" else safe_int(extra or "")
            category_service.assign_product(db, product, new_cat)
            await query.answer("Đã cập nhật danh mục.")
            await _refresh(query, product.id)  # type: ignore
            return
        if action in ("edit_name", "edit_desc", "edit_price", "edit_max", "add_stock"):
            context.user_data.clear()
            context.user_data["state"] = f"{action}:{product.id}"
            prompts = {
                "edit_name": "Nhập tên mới:",
                "edit_desc": "Nhập mô tả mới:",
                "edit_price": "Nhập giá mới (số):",
                "edit_max": "Nhập số lượng mua tối đa mỗi lần (số nguyên):",
                "add_stock": "Dán danh sách stock mới (mỗi dòng 1 item, ví dụ: email|password|note):",
            }
            await query.message.reply_text(prompts[action],
                                            reply_markup=keyboards.cancel_wizard_kb())
            return


# Helper to re-render product detail after toggle (workaround for inline closure)
async def _refresh(query, pid: int) -> None:
    with get_session() as db:
        product = product_service.get_product(db, pid)
        if not product:
            return
        text = (
            f"#{product.id} *{product.name}*\n"
            f"{product.description or '_(no desc)_'}\n\n"
            f"💲 {fmt_money(product.price)} • kho {product.stock_count}\n"
            f"Max/lần: {product.max_buy_quantity}\n"
            f"Active: {product.is_active} • Deleted: {product.is_deleted}"
        )
        try:
            await safe_edit(query, 
                text, parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_product_kb(product),
            )
        except Exception:
            pass


# ---------- Free-text wizard handlers (called from central dispatcher) ----------

async def handle_add_product_wizard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    state: str = context.user_data.get("state", "")
    np = context.user_data.setdefault("new_product", {})
    text = update.message.text

    if state == "addp:name":
        np["name"] = text.strip()
        context.user_data["state"] = "addp:desc"
        await update.message.reply_text("Nhập *mô tả*:", parse_mode=ParseMode.MARKDOWN,
                                        reply_markup=keyboards.cancel_wizard_kb())
        return
    if state == "addp:desc":
        np["description"] = text.strip()
        context.user_data["state"] = "addp:price"
        await update.message.reply_text("Nhập *giá* (số):", parse_mode=ParseMode.MARKDOWN,
                                        reply_markup=keyboards.cancel_wizard_kb())
        return
    if state == "addp:price":
        price = safe_decimal(text)
        if price is None or price <= 0:
            await update.message.reply_text("❌ Giá không hợp lệ. Nhập lại:",
                                            reply_markup=keyboards.cancel_wizard_kb())
            return
        np["price"] = price
        context.user_data["state"] = "addp:max"
        await update.message.reply_text("Nhập *số lượng mua tối đa mỗi lần* (số nguyên):",
                                        parse_mode=ParseMode.MARKDOWN,
                                        reply_markup=keyboards.cancel_wizard_kb())
        return
    if state == "addp:max":
        m = safe_int(text)
        if m is None or m <= 0:
            await update.message.reply_text("❌ Không hợp lệ. Nhập lại:",
                                            reply_markup=keyboards.cancel_wizard_kb())
            return
        np["max_buy_quantity"] = m
        context.user_data["state"] = "addp:items"
        await update.message.reply_text(
            "Dán danh sách stock (mỗi dòng 1 item, ví dụ:\n"
            "`email1|pass1|note`\n`email2|pass2|`\n\n"
            "Nhập `-` nếu chưa có stock.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.cancel_wizard_kb(),
        )
        return
    if state == "addp:items":
        items_raw = "" if text.strip() == "-" else text
        with get_session() as db:
            product = product_service.create_product(
                db,
                name=np["name"],
                description=np.get("description", ""),
                price=np["price"],
                max_buy_quantity=np["max_buy_quantity"],
                items_raw=items_raw,
            )
        await update.message.reply_text(
            f"✅ Đã tạo sản phẩm #{product.id} *{product.name}* "
            f"(stock {product.stock_count})",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.admin_menu(),
        )
        context.user_data.clear()
        return


async def handle_edit_product(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    state: str = context.user_data.get("state", "")
    action, pid_raw = state.split(":", 1)
    pid = safe_int(pid_raw)
    if pid is None:
        context.user_data.clear()
        return
    text = update.message.text

    with get_session() as db:
        product = product_service.get_product(db, pid)
        if not product:
            await update.message.reply_text("Không tìm thấy sản phẩm.")
            context.user_data.clear()
            return
        if action == "edit_name":
            product.name = text.strip()
        elif action == "edit_desc":
            product.description = text.strip()
        elif action == "edit_price":
            v = safe_decimal(text)
            if v is None or v <= 0:
                await update.message.reply_text("❌ Giá không hợp lệ. Nhập lại:")
                return
            product.price = v
        elif action == "edit_max":
            v = safe_int(text)
            if v is None or v <= 0:
                await update.message.reply_text("❌ Không hợp lệ. Nhập lại:")
                return
            product.max_buy_quantity = v
        elif action == "add_stock":
            added = product_service.add_stock(db, product, text)
            db.commit()
            await update.message.reply_text(
                f"✅ Đã thêm {added} item. Tồn kho hiện tại: {product.stock_count}",
                reply_markup=keyboards.admin_menu(),
            )
            context.user_data.clear()
            return
        db.commit()

    await update.message.reply_text("✅ Đã cập nhật.", reply_markup=keyboards.admin_menu())
    context.user_data.clear()


async def handle_category_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Free-text input for addcat:name and renamecat:<cid> states."""
    state: str = context.user_data.get("state", "")
    text = (update.message.text or "").strip()
    if not text:
        await update.message.reply_text("❌ Tên danh mục không được trống. Nhập lại:")
        return
    if len(text) > 100:
        await update.message.reply_text("❌ Tên danh mục quá dài (tối đa 100 ký tự). Nhập lại:")
        return

    with get_session() as db:
        if state == "addcat:name":
            cat = category_service.create_category(db, text)
            await update.message.reply_text(
                f"✅ Đã tạo danh mục *#{cat.id} {cat.name}*.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.admin_menu(),
            )
        elif state.startswith("renamecat:"):
            cid = safe_int(state.split(":", 1)[1])
            cat = category_service.get_category(db, cid) if cid else None
            if not cat:
                await update.message.reply_text("Không tìm thấy danh mục.")
            else:
                old = cat.name
                category_service.rename_category(db, cat, text)
                await update.message.reply_text(
                    f"✅ Đã đổi tên: *{old}* → *{cat.name}*.",
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboards.admin_menu(),
                )
    context.user_data.clear()


# ---------- Admin commands (text) ----------

@admin_only
async def cmd_add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if len(args) != 2:
        await update.message.reply_text("Cú pháp: /add_balance <telegram_user_id> <amount>")
        return
    tg_id = safe_int(args[0])
    amount = safe_decimal(args[1])
    if tg_id is None or amount is None or amount <= 0:
        await update.message.reply_text("❌ Tham số không hợp lệ.")
        return
    with get_session() as db:
        user = user_service.get_user_by_telegram(db, tg_id)
        if not user:
            await update.message.reply_text("Không tìm thấy user (user phải /start trước).")
            return
        balance_service.add_balance(db, user, amount, "admin_add",
                                    note=f"by admin {update.effective_user.id}")
        db.commit()
        new_bal = user.balance
        user_tg = user.telegram_id
    await update.message.reply_text(f"✅ Cộng {fmt_money(amount)}. Số dư mới: {fmt_money(new_bal)}")
    try:
        await context.bot.send_message(
            user_tg, f"💰 Bạn vừa được cộng {fmt_money(amount)}. Số dư mới: {fmt_money(new_bal)}"
        )
    except Exception as e:
        log.warning("Cannot notify user %s: %s", user_tg, e)


@admin_only
async def cmd_remove_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if len(args) != 2:
        await update.message.reply_text("Cú pháp: /remove_balance <telegram_user_id> <amount>")
        return
    tg_id = safe_int(args[0])
    amount = safe_decimal(args[1])
    if tg_id is None or amount is None or amount <= 0:
        await update.message.reply_text("❌ Tham số không hợp lệ.")
        return
    with get_session() as db:
        user = user_service.get_user_by_telegram(db, tg_id)
        if not user:
            await update.message.reply_text("Không tìm thấy user.")
            return
        ok = balance_service.deduct_balance(
            db, user, amount, "admin_remove", note=f"by admin {update.effective_user.id}"
        )
        if not ok:
            await update.message.reply_text("❌ Số dư user không đủ để trừ.")
            return
        db.commit()
        new_bal = user.balance
    await update.message.reply_text(f"✅ Trừ {fmt_money(amount)}. Số dư còn: {fmt_money(new_bal)}")


@admin_only
async def cmd_orders(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with get_session() as db:
        orders = order_service.list_recent_orders(db, limit=30)
    if not orders:
        await update.message.reply_text("Chưa có đơn nào.")
        return
    lines = ["📑 Orders gần nhất:"]
    for o in orders:
        lines.append(
            f"#{o.id} u{o.user_id} sp{o.product_id} SL{o.quantity} "
            f"{fmt_money(o.total_amount)} {o.payment_method} {o.status}"
        )
    await update.message.reply_text("\n".join(lines))


@admin_only
async def cmd_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    oid = safe_int(args[0]) if args else None
    if oid is None:
        await update.message.reply_text("Cú pháp: /order <order_id>")
        return
    with get_session() as db:
        order = db.get(Order, oid)
        if not order:
            await update.message.reply_text("Không tìm thấy.")
            return
        text = (
            f"Order #{order.id}\n"
            f"user_id (db): {order.user_id}\n"
            f"product_id: {order.product_id}\n"
            f"qty: {order.quantity}\n"
            f"total: {fmt_money(order.total_amount)}\n"
            f"method: {order.payment_method}\n"
            f"status: {order.status}\n"
            f"bank_code: {order.bank_code}\n"
            f"created_at: {order.created_at}\n"
            f"paid_at: {order.paid_at}"
        )
    await update.message.reply_text(text)


@admin_only
async def cmd_confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    oid = safe_int(args[0]) if args else None
    if oid is None:
        await update.message.reply_text("Cú pháp: /confirm_order <order_id>")
        return
    with get_session() as db:
        order = db.get(Order, oid)
        if not order:
            await update.message.reply_text("Không tìm thấy đơn.")
            return
        try:
            order, contents = order_service.confirm_bank_payment(db, order)
        except order_service.OrderError as e:
            await update.message.reply_text(f"❌ {e}")
            return
        # fetch user for notify
        user = db.get(User, order.user_id)
        user_tg = user.telegram_id if user else None
    await update.message.reply_text(f"✅ Đã xác nhận và giao đơn #{order.id}.")
    if user_tg:
        body = "\n".join(f"`{c}`" for c in contents)
        try:
            await context.bot.send_message(
                user_tg,
                f"✅ Đơn #{order.id} đã được xác nhận thanh toán.\n\nSản phẩm:\n{body}",
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            log.warning("Cannot notify user %s: %s", user_tg, e)


@admin_only
async def cmd_cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    oid = safe_int(args[0]) if args else None
    if oid is None:
        await update.message.reply_text("Cú pháp: /cancel_order <order_id>")
        return
    with get_session() as db:
        order = db.get(Order, oid)
        if not order:
            await update.message.reply_text("Không tìm thấy đơn.")
            return
        try:
            order_service.cancel_order(db, order)
        except order_service.OrderError as e:
            await update.message.reply_text(f"❌ {e}")
            return
    await update.message.reply_text(f"✅ Đã hủy đơn #{oid}.")


@admin_only
async def cmd_backup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Manually trigger a DB backup upload to the backup Telegram channel."""
    msg = await update.message.reply_text("⏳ Đang backup DB lên Telegram...")
    ok, result = await send_db_backup(
        context.bot,
        triggered_by=f"admin @{update.effective_user.username or update.effective_user.id}",
    )
    await msg.edit_text(result)


