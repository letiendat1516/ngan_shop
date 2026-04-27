"""User-facing handlers (commands + callback queries + free-text input).

All text is i18n via app/i18n.py. The user's language is stored in DB
(users.language) and resolved per request.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from .. import keyboards
from ..config import settings
from ..database import get_session
from ..i18n import t
from ..models import Order
from ..services import category_service, order_service, product_service, user_service
from ..utils import fmt_money, safe_int, vietqr_url

log = logging.getLogger(__name__)


async def safe_edit(query, text, **kwargs):
    """Edit message text, silently ignore 'message is not modified' errors."""
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if "message is not modified" in str(e).lower():
            return
        raise


def _get_lang(tg_user_id: int) -> str:
    """Resolve user's saved language. Defaults to 'vi'."""
    with get_session() as db:
        return user_service.get_language(db, tg_user_id)


def _is_banned(tg_user_id: int) -> bool:
    with get_session() as db:
        u = user_service.get_user_by_telegram(db, tg_user_id)
        return bool(u and u.is_banned)


# ---------- /start & main menu ----------

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tg_user = update.effective_user
    with get_session() as db:
        user = user_service.get_or_create_user(db, tg_user.id, tg_user.username)
        if user.is_banned:
            await update.message.reply_text(t("err.banned", user.language))
            return
        lang = user.language
    context.user_data.clear()
    await update.message.reply_text(
        t("welcome", lang),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.main_menu(lang),
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tg = update.effective_user
    if _is_banned(tg.id):
        await update.message.reply_text(t("err.banned", _get_lang(tg.id)))
        return
    lang = _get_lang(tg.id)
    await update.message.reply_text(t("menu", lang), reply_markup=keyboards.main_menu(lang))


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from ..utils import is_admin as _is_admin
    tg_user = update.effective_user
    lang = _get_lang(tg_user.id)
    if lang == "en":
        user_section = (
            "📖 *Customer commands:*\n"
            "/start — Open the main menu\n"
            "/menu — Re-open the menu\n"
            "/help — Show this help\n"
        )
    else:
        user_section = (
            "📖 *Lệnh dành cho khách hàng:*\n"
            "/start — Mở menu chính\n"
            "/menu — Mở lại menu\n"
            "/help — Hiển thị trợ giúp này\n"
        )
    admin_section = ""
    if tg_user and _is_admin(tg_user.id):
        admin_section = (
            "\n🛠 *Admin commands:*\n"
            "/admin — Open Admin Panel\n"
            "/add\\_balance `<tg_id>` `<amount>`\n"
            "/remove\\_balance `<tg_id>` `<amount>`\n"
            "/orders /order `<id>` /confirm\\_order `<id>` /cancel\\_order `<id>`\n"
            "/backup\n"
        )
    await update.message.reply_text(
        user_section + admin_section,
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=keyboards.main_menu(lang),
    )


# ---------- Menu callback dispatcher ----------

async def on_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    action = query.data.split(":", 1)[1]
    tg_id = query.from_user.id

    if _is_banned(tg_id):
        await query.answer(t("err.banned", _get_lang(tg_id)), show_alert=True)
        return

    lang = _get_lang(tg_id)

    # If the source message is a photo (e.g. QR), edit_message_text would fail.
    is_media = bool(query.message and (query.message.photo or query.message.document))

    async def _replace_with_text(text: str, **kwargs):
        if is_media:
            try:
                await query.message.delete()
            except Exception:
                pass
            await query.message.chat.send_message(text, **kwargs)
        else:
            await safe_edit(query, text, **kwargs)

    if action == "home":
        context.user_data.clear()
        await _replace_with_text(
            t("welcome", lang), parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.main_menu(lang),
        )
    elif action == "products":
        await _show_products(query, _replace_with_text, lang)
    elif action == "balance":
        await _show_balance(query, _replace_with_text, lang)
    elif action == "deposit":
        await _show_deposit(query, lang)
    elif action == "history":
        await _show_history(query, _replace_with_text, lang)
    elif action == "support":
        await _replace_with_text(
            t("support.text", lang, contact=settings.support_contact),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.back_to_menu(lang),
        )
    elif action == "language":
        await _replace_with_text(
            t("lang.title", lang),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.language_picker_kb(),
        )


# ---------- Language switch ----------

async def on_language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """lang:set:<vi|en>"""
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    if len(parts) < 3:
        return
    new_lang = parts[2]
    if new_lang not in ("vi", "en"):
        return
    tg = query.from_user
    with get_session() as db:
        user = user_service.get_or_create_user(db, tg.id, tg.username)
        user_service.set_language(db, user, new_lang)
    await safe_edit(
        query,
        t("lang.changed", new_lang) + "\n\n" + t("welcome", new_lang),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.main_menu(new_lang),
    )


# ---------- Products ----------

async def _show_products(query, replace, lang: str) -> None:
    """Show category list. If no categories exist, fall back to flat list."""
    with get_session() as db:
        cats = category_service.list_categories(db)
        counts = category_service.count_active_products_per_category(db)
        all_products = product_service.list_active_products(db)

    if not all_products:
        await replace(t("products.empty", lang), reply_markup=keyboards.back_to_menu(lang))
        return

    if not cats:
        await replace(
            t("products.pick_category", lang),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.products_list_kb(all_products, lang=lang),
        )
        return

    cat_rows = [(c, counts.get(c.id, 0)) for c in cats]
    uncat_count = counts.get(None, 0)
    if not any(cnt > 0 for _, cnt in cat_rows) and uncat_count == 0:
        await replace(t("products.empty", lang), reply_markup=keyboards.back_to_menu(lang))
        return
    await replace(
        t("products.pick_category", lang),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.categories_list_kb(cat_rows, uncat_count, lang=lang),
    )


async def _show_balance(query, replace, lang: str) -> None:
    with get_session() as db:
        user = user_service.get_or_create_user(db, query.from_user.id, query.from_user.username)
        balance = user.balance
    await replace(
        t("balance.title", lang, balance=fmt_money(balance)),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.back_to_menu(lang),
    )


async def _show_deposit(query, lang: str) -> None:
    user_id = query.from_user.id
    code = f"NAP{user_id}_{int(datetime.now(timezone.utc).timestamp())}"
    caption = t(
        "deposit.info", lang,
        bank=settings.bank_name,
        account_number=settings.bank_account_number,
        holder=settings.bank_account_holder,
        code=code,
    )
    qr_url = vietqr_url(0, code)
    try:
        await query.message.delete()
    except Exception:
        pass
    await query.message.chat.send_photo(
        photo=qr_url,
        caption=caption,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.back_to_menu(lang),
    )


async def _show_history(query, replace, lang: str) -> None:
    with get_session() as db:
        user = user_service.get_or_create_user(db, query.from_user.id, query.from_user.username)
        orders = order_service.list_user_orders(db, user, limit=10)
    if not orders:
        await replace(t("history.empty", lang), reply_markup=keyboards.back_to_menu(lang))
        return
    lines = [t("history.header", lang)]
    for o in orders:
        lines.append(
            f"#{o.id} • SL {o.quantity} • {fmt_money(o.total_amount)} • "
            f"{o.payment_method} • _{o.status}_"
        )
    await replace(
        "\n".join(lines), parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.back_to_menu(lang),
    )


# ---------- Product detail / buy flow ----------

async def on_category_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """cat:view:<id|none> → show all active products in that category."""
    query = update.callback_query
    await query.answer()
    lang = _get_lang(query.from_user.id)
    parts = query.data.split(":", 2)
    if len(parts) < 3:
        return
    raw = parts[2]
    cat_id: int | None = None if raw == "none" else safe_int(raw)
    if raw != "none" and cat_id is None:
        return

    with get_session() as db:
        products = product_service.list_active_by_category(db, cat_id)
        cat = category_service.get_category(db, cat_id) if cat_id is not None else None

    cat_name = cat.name if cat else t("products.uncategorized", lang)
    if not products:
        await safe_edit(
            query,
            t("products.in_category", lang, cat=cat_name) + "\n\n_(empty)_",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.back_to_menu(lang),
        )
        return
    await safe_edit(
        query,
        t("products.in_category", lang, cat=cat_name),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.products_list_kb(products, category_id=raw, lang=lang),
    )


async def on_product_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    lang = _get_lang(query.from_user.id)
    _, action, pid_raw = query.data.split(":", 2)
    pid = safe_int(pid_raw)
    if pid is None:
        return
    with get_session() as db:
        product = product_service.get_product(db, pid)
        if not product or product.is_deleted:
            await safe_edit(query, t("err.generic", lang), reply_markup=keyboards.back_to_menu(lang))
            return
        if action == "view":
            text = t(
                "products.detail", lang,
                name=product.name,
                desc=product.description or t("products.no_desc", lang),
                price=fmt_money(product.price),
                stock=product.stock_count,
                max=product.max_buy_quantity,
            )
            await safe_edit(
                query, text, parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.product_detail_kb(product, lang=lang),
            )
        elif action == "buy":
            if not product.is_active or product.stock_count <= 0:
                await query.answer(t("products.out_of_stock", lang), show_alert=True)
                return
            context.user_data["state"] = "buy:quantity"
            context.user_data["buy_product_id"] = product.id
            await query.message.reply_text(
                t("buy.ask_quantity", lang,
                  name=product.name, stock=product.stock_count, max=product.max_buy_quantity),
                parse_mode=ParseMode.MARKDOWN,
            )


async def handle_buy_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Called from the central text dispatcher when state == buy:quantity."""
    tg = update.effective_user
    lang = _get_lang(tg.id)
    qty = safe_int(update.message.text.strip())
    pid = context.user_data.get("buy_product_id")
    if pid is None:
        context.user_data.pop("state", None)
        return
    if qty is None or qty <= 0:
        await update.message.reply_text(t("buy.invalid_qty", lang))
        return

    with get_session() as db:
        user = user_service.get_or_create_user(db, tg.id, tg.username)
        product = product_service.get_product(db, pid)
        if not product or not product.is_active or product.is_deleted:
            await update.message.reply_text(
                t("products.out_of_stock", lang),
                reply_markup=keyboards.main_menu(lang),
            )
            context.user_data.clear()
            return
        if qty > product.stock_count:
            await update.message.reply_text(t("buy.exceeds_stock", lang, stock=product.stock_count))
            return
        if qty > product.max_buy_quantity:
            await update.message.reply_text(t("buy.exceeds_max", lang, max=product.max_buy_quantity))
            return

        try:
            order = order_service.create_pending_order(
                db, user, product, qty, payment_method="balance"
            )
        except order_service.OrderError as e:
            await update.message.reply_text(f"❌ {e}", reply_markup=keyboards.main_menu(lang))
            context.user_data.clear()
            return

        text = t(
            "buy.summary", lang,
            name=product.name, qty=order.quantity,
            price=fmt_money(product.price),
            total=fmt_money(order.total_amount),
        )
        await update.message.reply_text(
            text, parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.payment_method_kb(order.id, lang=lang),
        )
    context.user_data.clear()


# ---------- Payment ----------

async def on_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    lang = _get_lang(query.from_user.id)
    _, method, oid_raw = query.data.split(":", 2)
    oid = safe_int(oid_raw)
    if oid is None:
        return

    with get_session() as db:
        order = db.get(Order, oid)
        if order is None:
            await safe_edit(query, t("err.generic", lang), reply_markup=keyboards.back_to_menu(lang))
            return
        user = user_service.get_or_create_user(db, query.from_user.id, query.from_user.username)
        if order.user_id != user.id:
            await query.answer("Not your order.", show_alert=True)
            return

        if method == "cancel":
            try:
                order_service.cancel_order(db, order)
                await safe_edit(
                    query, t("pay.cancelled", lang, order_id=order.id),
                    reply_markup=keyboards.back_to_menu(lang),
                )
            except order_service.OrderError as e:
                await safe_edit(query, str(e), reply_markup=keyboards.back_to_menu(lang))
            return

        if method == "balance":
            try:
                order, contents = order_service.pay_with_balance(db, user, order)
            except order_service.OrderError as e:
                msg = str(e)
                if "không đủ" in msg.lower() or "insufficient" in msg.lower():
                    db.refresh(user)
                    msg = t("pay.balance.insufficient", lang,
                            balance=fmt_money(user.balance),
                            need=fmt_money(order.total_amount))
                await safe_edit(
                    query, msg, parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboards.back_to_menu(lang),
                )
                return
            db.refresh(user)
            await _send_delivery(query, order, contents, user.balance, lang)
            return

        if method == "bank":
            order.payment_method = "bank_transfer"
            db.commit()
            caption = t(
                "pay.bank.info", lang,
                amount=fmt_money(order.total_amount),
                bank=settings.bank_name,
                account_number=settings.bank_account_number,
                holder=settings.bank_account_holder,
                code=order.bank_code,
            ) + f"\n\n*Order #DH{order.id}*"
            qr_url = vietqr_url(int(order.total_amount), order.bank_code)
            try:
                await query.message.delete()
            except Exception:
                pass
            await query.message.chat.send_photo(
                photo=qr_url,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.back_to_menu(lang),
            )


async def _send_delivery(query, order, contents, balance, lang: str) -> None:
    body = "\n".join(f"`{c}`" for c in contents)
    text = (
        t("pay.balance.success", lang, order_id=order.id, balance=fmt_money(balance))
        + "\n\n" + t("pay.delivered_header", lang) + "\n" + body
    )
    await safe_edit(
        query, text, parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.back_to_menu(lang),
    )

