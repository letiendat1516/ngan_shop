"""Internationalization (i18n) — Vietnamese / English.

Usage:
    from .i18n import t
    text = t("welcome", lang="en")           # → "Welcome to the Shop!"
    text = t("balance.current", lang="vi", amount="50,000đ")
"""
from __future__ import annotations

from typing import Any

DEFAULT_LANG = "vi"
SUPPORTED_LANGS = ("vi", "en")

LANG_NAMES = {
    "vi": "🇻🇳 Tiếng Việt",
    "en": "🇬🇧 English",
}

_TRANSLATIONS: dict[str, dict[str, str]] = {
    # ── Main menu / generic ─────────────────────────────────────────────
    "welcome": {
        "vi": "👋 *Chào mừng đến với Shop!*\n\nĐây là bot bán sản phẩm số/tài khoản hợp pháp.\nChọn một mục bên dưới để bắt đầu:",
        "en": "👋 *Welcome to the Shop!*\n\nThis bot sells legal digital products / accounts.\nPick an option below to get started:",
    },
    "menu": {"vi": "Menu:", "en": "Menu:"},
    "btn.products": {"vi": "🛒 Xem sản phẩm", "en": "🛒 Browse products"},
    "btn.balance": {"vi": "💰 Số dư", "en": "💰 Balance"},
    "btn.deposit": {"vi": "➕ Nạp tiền", "en": "➕ Top up"},
    "btn.history": {"vi": "📜 Lịch sử đơn hàng", "en": "📜 Order history"},
    "btn.support": {"vi": "🛟 Hỗ trợ", "en": "🛟 Support"},
    "btn.language": {"vi": "🌐 Ngôn ngữ / Language", "en": "🌐 Language / Ngôn ngữ"},
    "btn.back_menu": {"vi": "⬅️ Về menu", "en": "⬅️ Back to menu"},
    "btn.back_list": {"vi": "⬅️ Danh sách", "en": "⬅️ Back to list"},
    "btn.back_categories": {"vi": "⬅️ Danh mục", "en": "⬅️ Categories"},
    "btn.buy_now": {"vi": "🛍 Mua ngay", "en": "🛍 Buy now"},
    "btn.cancel_order": {"vi": "❌ Hủy đơn", "en": "❌ Cancel order"},
    "btn.pay_balance": {"vi": "💳 Trả bằng số dư", "en": "💳 Pay with balance"},
    "btn.pay_bank": {"vi": "🏦 Chuyển khoản ngân hàng", "en": "🏦 Bank transfer"},
    "btn.other_category": {"vi": "📦 Khác ({n})", "en": "📦 Other ({n})"},

    # ── Language picker ─────────────────────────────────────────────────
    "lang.title": {
        "vi": "🌐 *Chọn ngôn ngữ:*",
        "en": "🌐 *Choose your language:*",
    },
    "lang.changed": {
        "vi": "✅ Đã chuyển sang Tiếng Việt.",
        "en": "✅ Language switched to English.",
    },

    # ── Products ────────────────────────────────────────────────────────
    "products.empty": {
        "vi": "Chưa có sản phẩm nào.",
        "en": "No products yet.",
    },
    "products.pick_category": {
        "vi": "🏷 *Chọn danh mục:*",
        "en": "🏷 *Pick a category:*",
    },
    "products.in_category": {
        "vi": "📦 *Sản phẩm trong {cat}:*",
        "en": "📦 *Products in {cat}:*",
    },
    "products.uncategorized": {"vi": "Khác", "en": "Other"},
    "products.detail": {
        # placeholders: name, desc, price, stock, max
        "vi": "📦 *{name}*\n\n{desc}\n\n💲 Giá: *{price}*\n📦 Tồn kho: *{stock}*\n🛒 Mua tối đa/lần: {max}",
        "en": "📦 *{name}*\n\n{desc}\n\n💲 Price: *{price}*\n📦 Stock: *{stock}*\n🛒 Max per order: {max}",
    },
    "products.out_of_stock": {
        "vi": "❌ Sản phẩm đã hết hàng hoặc đang tạm tắt.",
        "en": "❌ This product is out of stock or unavailable.",
    },
    "products.no_desc": {"vi": "_(không có mô tả)_", "en": "_(no description)_"},

    # ── Buy flow ────────────────────────────────────────────────────────
    "buy.ask_quantity": {
        "vi": "Bạn muốn mua *bao nhiêu* {name}?\n\nTồn kho: {stock} • Tối đa/lần: {max}\nNhập một con số:",
        "en": "How many *{name}* do you want?\n\nStock: {stock} • Max/order: {max}\nEnter a number:",
    },
    "buy.invalid_qty": {
        "vi": "❌ Số lượng không hợp lệ. Nhập một số nguyên dương.",
        "en": "❌ Invalid quantity. Please enter a positive integer.",
    },
    "buy.exceeds_stock": {
        "vi": "❌ Vượt quá tồn kho ({stock}). Nhập số nhỏ hơn.",
        "en": "❌ Exceeds stock ({stock}). Enter a smaller number.",
    },
    "buy.exceeds_max": {
        "vi": "❌ Vượt quá giới hạn mua tối đa ({max}/lần).",
        "en": "❌ Exceeds the per-order limit ({max}).",
    },
    "buy.summary": {
        "vi": "🧾 *Xác nhận đơn hàng*\n\n📦 SP: *{name}*\n🔢 Số lượng: *{qty}*\n💲 Đơn giá: {price}\n💰 *Tổng: {total}*\n\nChọn phương thức thanh toán:",
        "en": "🧾 *Confirm order*\n\n📦 Product: *{name}*\n🔢 Quantity: *{qty}*\n💲 Unit price: {price}\n💰 *Total: {total}*\n\nChoose a payment method:",
    },

    # ── Payment ─────────────────────────────────────────────────────────
    "pay.balance.insufficient": {
        "vi": "❌ Số dư không đủ. Bạn còn *{balance}*, cần *{need}*.\nVui lòng nạp thêm tiền.",
        "en": "❌ Insufficient balance. You have *{balance}*, need *{need}*.\nPlease top up first.",
    },
    "pay.balance.success": {
        "vi": "✅ *Thanh toán thành công!*\n\nĐơn #DH{order_id} đã được giao bên dưới.\nSố dư còn lại: *{balance}*",
        "en": "✅ *Payment successful!*\n\nOrder #DH{order_id} has been delivered below.\nRemaining balance: *{balance}*",
    },
    "pay.bank.info": {
        # placeholders: amount, bank, account_number, holder, code
        "vi": "🏦 *Thanh toán chuyển khoản*\n\n• Số tiền: *{amount}*\n• Ngân hàng: {bank}\n• Số TK: `{account_number}`\n• Chủ TK: {holder}\n• *Nội dung CK (BẮT BUỘC):* `{code}`\n\nQuét QR phía trên hoặc chuyển khoản thủ công.\nĐơn ở trạng thái *pending* — bot sẽ tự động giao hàng sau khi nhận được tiền (1–60 giây).\nNếu sau 5 phút chưa nhận được, hãy báo admin.",
        "en": "🏦 *Bank transfer payment*\n\n• Amount: *{amount}*\n• Bank: {bank}\n• Account #: `{account_number}`\n• Holder: {holder}\n• *Transfer note (REQUIRED):* `{code}`\n\nScan the QR above or transfer manually.\nThe order is *pending* — the bot will auto-deliver once payment is received (1–60s).\nIf nothing happens after 5 minutes, please contact the admin.",
    },
    "pay.cancelled": {
        "vi": "❌ Đã hủy đơn #DH{order_id}.",
        "en": "❌ Order #DH{order_id} has been cancelled.",
    },
    "pay.delivered_header": {
        "vi": "🎁 *Sản phẩm của bạn:*",
        "en": "🎁 *Your delivered items:*",
    },
    "pay.auto_delivered": {
        "vi": "✅ Đã nhận thanh toán cho đơn #DH{order_id}!\nSản phẩm đã được giao bên dưới.",
        "en": "✅ Payment received for order #DH{order_id}!\nYour items are delivered below.",
    },

    # ── Balance / Deposit ───────────────────────────────────────────────
    "balance.title": {
        "vi": "💰 *Số dư của bạn:* {balance}",
        "en": "💰 *Your balance:* {balance}",
    },
    "deposit.info": {
        "vi": "➕ *Nạp tiền vào tài khoản*\n\nChuyển khoản với thông tin sau:\n\n• Ngân hàng: {bank}\n• Số TK: `{account_number}`\n• Chủ TK: {holder}\n• *Nội dung CK (BẮT BUỘC):* `{code}`\n\nQuét QR phía trên hoặc chuyển khoản thủ công.\nSố tiền sẽ tự động cộng vào tài khoản sau 1–60 giây.\nNếu sau 5 phút chưa nhận được, hãy báo admin.",
        "en": "➕ *Top up your balance*\n\nTransfer with the following details:\n\n• Bank: {bank}\n• Account #: `{account_number}`\n• Holder: {holder}\n• *Transfer note (REQUIRED):* `{code}`\n\nScan the QR above or transfer manually.\nThe amount will be credited automatically within 1–60 seconds.\nIf nothing happens after 5 minutes, please contact the admin.",
    },
    "deposit.received": {
        "vi": "💰 *Đã nạp thành công!*\n\nSố tiền: *{amount}*\nSố dư mới: *{balance}*",
        "en": "💰 *Top-up successful!*\n\nAmount: *{amount}*\nNew balance: *{balance}*",
    },

    # ── Order history ───────────────────────────────────────────────────
    "history.empty": {
        "vi": "📜 Bạn chưa có đơn hàng nào.",
        "en": "📜 You don't have any orders yet.",
    },
    "history.header": {
        "vi": "📜 *Lịch sử đơn hàng (10 gần nhất):*\n",
        "en": "📜 *Order history (last 10):*\n",
    },

    # ── Support ─────────────────────────────────────────────────────────
    "support.text": {
        "vi": "🛟 *Hỗ trợ*\n\nLiên hệ admin: {contact}\n\nVui lòng cung cấp mã đơn (DH...) hoặc mã nạp (NAP...) khi cần được hỗ trợ.",
        "en": "🛟 *Support*\n\nContact admin: {contact}\n\nPlease provide your order ID (DH…) or top-up code (NAP…) when reaching out.",
    },

    # ── Errors / generic ────────────────────────────────────────────────
    "err.generic": {
        "vi": "❌ Có lỗi xảy ra. Vui lòng thử lại.",
        "en": "❌ Something went wrong. Please try again.",
    },
    "err.banned": {
        "vi": "🚫 Tài khoản của bạn đã bị khóa. Vui lòng liên hệ admin.",
        "en": "🚫 Your account has been banned. Please contact the admin.",
    },
    "err.use_start": {
        "vi": "Dùng /start để mở menu.",
        "en": "Use /start to open the menu.",
    },
    "err.flow_cancelled": {
        "vi": "Đã hủy thao tác trước đó. Dùng /start để mở menu.",
        "en": "Previous action cancelled. Use /start to open the menu.",
    },
}


def t(key: str, lang: str = DEFAULT_LANG, **kwargs: Any) -> str:
    """Translate a key. Falls back to Vietnamese if key/lang missing."""
    lang = lang if lang in SUPPORTED_LANGS else DEFAULT_LANG
    bundle = _TRANSLATIONS.get(key)
    if not bundle:
        return key  # missing key — show key for debugging
    text = bundle.get(lang) or bundle.get(DEFAULT_LANG) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text

