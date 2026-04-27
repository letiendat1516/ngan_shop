"""Auto-confirm bank payments by polling sieuthicode.net.

Banks (especially MB) frequently strip non-alphanumeric chars from the
transfer memo, so a payment for `DH5_5499996141` arrives as something like
`... QR DH55499996141ABCDEF /XXXX`. The parser must therefore:
  - Extract the digit-string after DH/NAP.
  - Try splitting it back into <order_id>+<extra> (for DH) or
    <telegram_id>+<extra> (for NAP) by validating against the DB.

For each new credit transaction:
- If matched DH<order_id> → confirm the order if amount >= total.
- If matched NAP<telegram_id> → top up that user's balance with creditAmount.
- Idempotency is guaranteed via the `processed_bank_tx` table.
"""
from __future__ import annotations

import logging
import re
from decimal import Decimal
from typing import Optional

import httpx
from telegram import Bot
from telegram.constants import ParseMode

from ..config import settings
from ..database import get_session
from ..models import Order, ProcessedBankTx, User
from ..services import balance_service, order_service, user_service
from ..utils import md2_escape

log = logging.getLogger(__name__)

# Prefix + greedy run of digits — we resolve the boundary manually below.
_DH_RE = re.compile(r"DH(\d+)", re.IGNORECASE)
_NAP_RE = re.compile(r"NAP(\d+)", re.IGNORECASE)

# Realistic bounds
_MIN_TG_LEN, _MAX_TG_LEN = 6, 13     # Telegram numeric IDs
_MIN_ORDER_LEN, _MAX_ORDER_LEN = 1, 7


async def _fetch_history() -> Optional[list[dict]]:
    url = settings.sieuthicode_api_url
    if not url:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
        if data.get("status") != "success":
            log.warning("Sieuthicode API non-success: %s", data)
            return None
        return data.get("TranList", []) or []
    except Exception as e:
        log.warning("Sieuthicode fetch failed: %s", e)
        return None


async def poll_and_process(bot: Bot) -> None:
    txs = await _fetch_history()
    if not txs:
        return
    for tx in txs:
        try:
            await _handle_one_tx(bot, tx)
        except Exception as e:
            log.exception("Error processing tx %s: %s", tx.get("tranId"), e)


# ---------- Smart parsers ----------

def _resolve_telegram_id(digit_str: str) -> Optional[int]:
    """Find which prefix of digit_str is a real telegram_id (existing user).
    Tries longest-first to avoid matching a shorter coincidence."""
    with get_session() as db:
        for n in range(min(_MAX_TG_LEN, len(digit_str)), _MIN_TG_LEN - 1, -1):
            try:
                candidate = int(digit_str[:n])
            except ValueError:
                continue
            if user_service.get_user_by_telegram(db, candidate):
                return candidate
    return None


def _resolve_order_id(digit_str: str) -> Optional[int]:
    """Find which prefix of digit_str maps to an existing pending order.
    Tries shortest-first because order IDs auto-increment from 1."""
    with get_session() as db:
        for n in range(_MIN_ORDER_LEN, min(_MAX_ORDER_LEN, len(digit_str)) + 1):
            try:
                candidate = int(digit_str[:n])
            except ValueError:
                continue
            order = db.get(Order, candidate)
            if order and order.status == "pending":
                return candidate
    return None


# ---------- Per-transaction handler ----------

async def _handle_one_tx(bot: Bot, tx: dict) -> None:
    tran_id = str(tx.get("tranId") or "").strip()
    if not tran_id:
        return

    # Skip already-processed (idempotency)
    with get_session() as db:
        if db.get(ProcessedBankTx, tran_id) is not None:
            return

    desc = str(tx.get("description") or "")
    try:
        amount = Decimal(str(tx.get("creditAmount") or "0"))
    except Exception:
        amount = Decimal("0")
    if amount <= 0:
        _mark_processed(tran_id, amount, desc, "skip_non_credit")
        return

    # 1) Try DH first — pending order match
    m = _DH_RE.search(desc)
    if m:
        order_id = _resolve_order_id(m.group(1))
        if order_id is not None:
            await _try_confirm_order(bot, tran_id, order_id, amount, desc)
            return

    # 2) Try NAP — deposit
    m = _NAP_RE.search(desc)
    if m:
        tg_id = _resolve_telegram_id(m.group(1))
        if tg_id is not None:
            await _try_credit_deposit(bot, tran_id, tg_id, amount, desc)
            return

    # Unmatched
    _mark_processed(tran_id, amount, desc, "unmatched")
    await _notify_admin(
        bot,
        f"⚠️ *Giao dịch không khớp*\n"
        f"`{tran_id}` • +{int(amount):,}đ\n"
        f"Nội dung: `{desc[:200]}`",
    )


# ---------- Order auto-confirm ----------

async def _try_confirm_order(bot: Bot, tran_id: str, order_id: int,
                             amount: Decimal, desc: str) -> None:
    with get_session() as db:
        order = db.get(Order, order_id)
        if not order:
            _mark_processed(tran_id, amount, desc, f"order:{order_id}:not_found")
            await _notify_admin(bot,
                f"⚠️ Không tìm thấy đơn `#DH{order_id}` cho tx `{tran_id}` (+{int(amount):,}đ)")
            return

        if order.status != "pending":
            _mark_processed(tran_id, amount, desc, f"order:{order_id}:already_{order.status}")
            return

        # Be strict: accept >= total (user may pay extra; underpay = manual)
        order_total = Decimal(str(order.total_amount))
        if amount < order_total:
            _mark_processed(tran_id, amount, desc, f"order:{order_id}:amount_mismatch")
            await _notify_admin(bot,
                f"⚠️ Đơn `#DH{order_id}` chờ {int(order_total):,}đ "
                f"nhưng nhận chỉ {int(amount):,}đ — không tự xác nhận.\n"
                f"tx: `{tran_id}`")
            return

        try:
            order, contents = order_service.confirm_bank_payment(db, order)
        except order_service.OrderError as e:
            _mark_processed(tran_id, amount, desc, f"order:{order_id}:err")
            await _notify_admin(bot,
                f"❌ Tự xác nhận `#DH{order_id}` thất bại: {e}\ntx `{tran_id}`")
            return

        user = db.get(User, order.user_id)
        user_tg = user.telegram_id if user else None

    _mark_processed(tran_id, amount, desc, f"order:{order_id}:delivered")

    if user_tg:
        body = "\n".join(f"`{md2_escape(c)}`" for c in contents)
        amt_str = md2_escape(f"{int(amount):,}đ")
        try:
            await bot.send_message(
                user_tg,
                f"✅ *Đơn \\#DH{order_id} đã được thanh toán tự động\\!*\n"
                f"Số tiền: *\\+{amt_str}*\n\n"
                f"Sản phẩm của bạn:\n{body}",
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        except Exception as e:
            log.warning("Notify user %s failed: %s", user_tg, e)

    await _notify_admin(bot,
        f"✅ *Auto-confirm đơn `#DH{order_id}`*\n"
        f"User: `{user_tg}` • +{int(amount):,}đ\ntx: `{tran_id}`")


# ---------- Deposit auto-credit ----------

async def _try_credit_deposit(bot: Bot, tran_id: str, tg_id: int,
                              amount: Decimal, desc: str) -> None:
    with get_session() as db:
        user = user_service.get_user_by_telegram(db, tg_id)
        if not user:
            _mark_processed(tran_id, amount, desc, f"deposit:{tg_id}:no_user")
            await _notify_admin(bot,
                f"⚠️ Nạp `NAP{tg_id}` (+{int(amount):,}đ) nhưng không tìm thấy user. tx `{tran_id}`")
            return

        balance_service.add_balance(
            db, user, amount, tx_type="deposit",
            note=f"auto-credit tx={tran_id}",
        )
        db.commit()
        new_bal = user.balance

    _mark_processed(tran_id, amount, desc, f"deposit:{tg_id}")

    try:
        amt_str = md2_escape(f"{int(amount):,}đ")
        bal_str = md2_escape(f"{int(Decimal(str(new_bal))):,}đ")
        await bot.send_message(
            tg_id,
            f"💰 Đã nhận nạp *\\+{amt_str}*\\.\n"
            f"Số dư mới: *{bal_str}*",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
    except Exception as e:
        log.warning("Notify deposit user %s failed: %s", tg_id, e)

    await _notify_admin(bot,
        f"💰 *Auto-deposit* user `{tg_id}` +{int(amount):,}đ\ntx `{tran_id}`")


# ---------- Helpers ----------

def _mark_processed(tran_id: str, amount: Decimal, desc: str, matched_to: str) -> None:
    with get_session() as db:
        if db.get(ProcessedBankTx, tran_id) is None:
            db.add(ProcessedBankTx(
                tran_id=tran_id,
                amount=amount,
                description=desc[:1000],
                matched_to=matched_to,
            ))
            db.commit()


async def _notify_admin(bot: Bot, text: str) -> None:
    target = settings.primary_admin_id
    if not target:
        return
    try:
        await bot.send_message(target, text, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("Notify admin failed: %s", e)

