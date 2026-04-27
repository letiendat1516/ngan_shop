"""Inline keyboard builders."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .i18n import t, LANG_NAMES, SUPPORTED_LANGS


def main_menu(lang: str = "vi") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(t("btn.products", lang), callback_data="menu:products")],
        [
            InlineKeyboardButton(t("btn.balance", lang), callback_data="menu:balance"),
            InlineKeyboardButton(t("btn.deposit", lang), callback_data="menu:deposit"),
        ],
        [InlineKeyboardButton(t("btn.history", lang), callback_data="menu:history")],
        [
            InlineKeyboardButton(t("btn.support", lang), callback_data="menu:support"),
            InlineKeyboardButton(t("btn.language", lang), callback_data="menu:language"),
        ],
    ])


def language_picker_kb() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(LANG_NAMES[code], callback_data=f"lang:set:{code}")]
            for code in SUPPORTED_LANGS]
    rows.append([InlineKeyboardButton("⬅️", callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def back_to_menu(lang: str = "vi") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t("btn.back_menu", lang), callback_data="menu:home")]])


def products_list_kb(products, category_id: int | str | None = None, lang: str = "vi") -> InlineKeyboardMarkup:
    """`category_id` controls the back button."""
    rows = []
    for p in products:
        rows.append([InlineKeyboardButton(
            f"{p.name} — {int(p.price):,}đ ({p.stock_count})",
            callback_data=f"product:view:{p.id}",
        )])
    if category_id is None:
        rows.append([InlineKeyboardButton(t("btn.back_menu", lang), callback_data="menu:home")])
    else:
        rows.append([InlineKeyboardButton(t("btn.back_categories", lang), callback_data="menu:products")])
    return InlineKeyboardMarkup(rows)


def categories_list_kb(categories, uncategorized_count: int = 0, lang: str = "vi") -> InlineKeyboardMarkup:
    rows = []
    for cat, cnt in categories:
        if cnt <= 0:
            continue
        rows.append([InlineKeyboardButton(
            f"🏷 {cat.name} ({cnt})",
            callback_data=f"cat:view:{cat.id}",
        )])
    if uncategorized_count > 0:
        rows.append([InlineKeyboardButton(
            t("btn.other_category", lang, n=uncategorized_count),
            callback_data="cat:view:none",
        )])
    rows.append([InlineKeyboardButton(t("btn.back_menu", lang), callback_data="menu:home")])
    return InlineKeyboardMarkup(rows)


def product_detail_kb(product, lang: str = "vi") -> InlineKeyboardMarkup:
    rows = []
    if product.is_active and product.stock_count > 0:
        rows.append([InlineKeyboardButton(t("btn.buy_now", lang), callback_data=f"product:buy:{product.id}")])
    rows.append([InlineKeyboardButton(t("btn.back_list", lang), callback_data="menu:products")])
    return InlineKeyboardMarkup(rows)


def payment_method_kb(order_id: int, lang: str = "vi") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(t("btn.pay_balance", lang), callback_data=f"pay:balance:{order_id}")],
        [InlineKeyboardButton(t("btn.pay_bank", lang), callback_data=f"pay:bank:{order_id}")],
        [InlineKeyboardButton(t("btn.cancel_order", lang), callback_data=f"pay:cancel:{order_id}")],
    ])


def admin_orders_kb(orders) -> InlineKeyboardMarkup:
    """Each order gets its own row with a detail button.
    Pending bank-transfer orders also get ✅ Xác nhận and ❌ Hủy inline."""
    rows = []
    for o in orders:
        status_icon = {
            "pending": "🟡",
            "delivered": "✅",
            "cancelled": "❌",
        }.get(o.status, "⚪")
        method_icon = "🏦" if o.payment_method == "bank_transfer" else "💳"
        # Main info row — click to view detail
        rows.append([InlineKeyboardButton(
            f"{status_icon}{method_icon} #{o.id} • {int(o.total_amount):,}đ • {o.status}",
            callback_data=f"adminorder:view:{o.id}",
        )])
        # Action buttons only for pending orders
        if o.status == "pending":
            action_row = []
            if o.payment_method == "bank_transfer":
                action_row.append(InlineKeyboardButton(
                    "✅ Xác nhận", callback_data=f"adminorder:confirm:{o.id}"
                ))
            action_row.append(InlineKeyboardButton(
                "❌ Hủy", callback_data=f"adminorder:cancel:{o.id}"
            ))
            rows.append(action_row)
    rows.append([InlineKeyboardButton("⬅️ Admin menu", callback_data="admin:menu")])
    return InlineKeyboardMarkup(rows)


def admin_order_detail_kb(order) -> InlineKeyboardMarkup:
    """Action buttons shown in the order detail view."""
    rows = []
    if order.status == "pending":
        if order.payment_method == "bank_transfer":
            rows.append([InlineKeyboardButton(
                "✅ Xác nhận & Giao hàng", callback_data=f"adminorder:confirm:{order.id}"
            )])
        rows.append([InlineKeyboardButton(
            "❌ Hủy đơn", callback_data=f"adminorder:cancel:{order.id}"
        )])
    rows.append([InlineKeyboardButton("⬅️ Danh sách đơn", callback_data="admin:list_orders")])
    return InlineKeyboardMarkup(rows)


def cancel_wizard_kb() -> InlineKeyboardMarkup:
    """Single ❌ Hủy button used in all multi-step admin wizards."""
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("❌ Hủy thao tác", callback_data="admin:cancel_wizard")
    ]])


def admin_menu() -> InlineKeyboardMarkup:    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Thêm sản phẩm", callback_data="admin:add_product")],
        [InlineKeyboardButton("📦 Sản phẩm", callback_data="admin:list_products")],
        [InlineKeyboardButton("🏷 Danh mục", callback_data="admin:list_categories")],
        [InlineKeyboardButton("📑 Đơn hàng", callback_data="admin:list_orders")],
        [InlineKeyboardButton("👥 Users", callback_data="admin:list_users")],
        [InlineKeyboardButton("📖 Danh sách lệnh", callback_data="admin:help")],
        [InlineKeyboardButton("❌ Đóng", callback_data="admin:close")],
    ])


def admin_categories_kb(categories) -> InlineKeyboardMarkup:
    rows = []
    for c in categories:
        rows.append([InlineKeyboardButton(
            f"🏷 #{c.id} {c.name}",
            callback_data=f"admincat:view:{c.id}",
        )])
    rows.append([InlineKeyboardButton("➕ Thêm danh mục", callback_data="admincat:add")])
    rows.append([InlineKeyboardButton("⬅️ Admin menu", callback_data="admin:menu")])
    return InlineKeyboardMarkup(rows)


def admin_category_detail_kb(category) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Đổi tên", callback_data=f"admincat:rename:{category.id}")],
        [InlineKeyboardButton("🗑 Xóa danh mục", callback_data=f"admincat:delete:{category.id}")],
        [InlineKeyboardButton("⬅️ Danh sách", callback_data="admin:list_categories")],
    ])


def admin_pick_category_kb(categories, product_id: int) -> InlineKeyboardMarkup:
    """Used when admin assigns a category to a product."""
    rows = []
    for c in categories:
        rows.append([InlineKeyboardButton(
            f"🏷 {c.name}", callback_data=f"adminp:set_cat:{product_id}:{c.id}"
        )])
    rows.append([InlineKeyboardButton(
        "📦 Bỏ trống (Khác)", callback_data=f"adminp:set_cat:{product_id}:none"
    )])
    rows.append([InlineKeyboardButton("⬅️ Hủy", callback_data=f"adminp:view:{product_id}")])
    return InlineKeyboardMarkup(rows)


def admin_product_kb(product) -> InlineKeyboardMarkup:
    toggle_label = "🔴 Tắt bán" if product.is_active else "🟢 Bật bán"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✏️ Sửa tên", callback_data=f"adminp:edit_name:{product.id}"),
            InlineKeyboardButton("📝 Sửa mô tả", callback_data=f"adminp:edit_desc:{product.id}"),
        ],
        [
            InlineKeyboardButton("💲 Sửa giá", callback_data=f"adminp:edit_price:{product.id}"),
            InlineKeyboardButton("🔢 Max/lần", callback_data=f"adminp:edit_max:{product.id}"),
        ],
        [
            InlineKeyboardButton("📥 Thêm stock", callback_data=f"adminp:add_stock:{product.id}"),
            InlineKeyboardButton(toggle_label, callback_data=f"adminp:toggle:{product.id}"),
        ],
        [InlineKeyboardButton("🏷 Đổi danh mục", callback_data=f"adminp:pick_cat:{product.id}")],
        [InlineKeyboardButton("🗑 Xóa (soft)", callback_data=f"adminp:delete:{product.id}")],
        [InlineKeyboardButton("⬅️ Về danh sách", callback_data="admin:list_products")],
    ])


def admin_users_list_kb(users) -> InlineKeyboardMarkup:
    """Each user is a tap-able button → opens detail view with CRUD actions."""
    rows = []
    for u in users:
        ban_icon = "🚫 " if u.is_banned else ""
        rows.append([InlineKeyboardButton(
            f"{ban_icon}#{u.id} tg:{u.telegram_id} @{u.username or '-'} • {int(u.balance):,}đ",
            callback_data=f"adminuser:view:{u.telegram_id}",
        )])
    rows.append([InlineKeyboardButton("⬅️ Admin menu", callback_data="admin:menu")])
    return InlineKeyboardMarkup(rows)


def admin_user_detail_kb(user) -> InlineKeyboardMarkup:
    ban_btn = (
        InlineKeyboardButton("✅ Bỏ ban", callback_data=f"adminuser:unban:{user.telegram_id}")
        if user.is_banned else
        InlineKeyboardButton("🚫 Ban user", callback_data=f"adminuser:ban:{user.telegram_id}")
    )
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("➕ Cộng tiền", callback_data=f"adminuser:add_bal:{user.telegram_id}"),
            InlineKeyboardButton("➖ Trừ tiền", callback_data=f"adminuser:sub_bal:{user.telegram_id}"),
        ],
        [
            InlineKeyboardButton("📜 Lịch sử đơn", callback_data=f"adminuser:orders:{user.telegram_id}"),
            ban_btn,
        ],
        [InlineKeyboardButton("⬅️ Danh sách users", callback_data="admin:list_users")],
    ])

