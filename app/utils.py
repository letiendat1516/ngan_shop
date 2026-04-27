"""Common helpers."""
from __future__ import annotations

import re
import urllib.parse
from decimal import Decimal

from .config import settings


def is_admin(telegram_id: int) -> bool:
    return telegram_id in settings.admin_ids


def fmt_money(amount) -> str:
    """Format a money number with thousands separators, no decimals if integer."""
    try:
        d = Decimal(str(amount))
    except Exception:
        return str(amount)
    if d == d.to_integral_value():
        return f"{int(d):,}đ"
    return f"{d:,.2f}đ"


def safe_int(value: str) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def safe_decimal(value: str) -> Decimal | None:
    try:
        return Decimal(str(value).replace(",", "."))
    except Exception:
        return None


# Telegram MarkdownV2 reserved characters that MUST be escaped when used as
# literal text (not inside ` ` or *...* markers). Reference:
# https://core.telegram.org/bots/api#markdownv2-style
_MD_V2_SPECIALS = r"_*[]()~`>#+-=|{}.!\\"
_MD_V2_RE = re.compile(r"([" + re.escape(_MD_V2_SPECIALS) + "])")


def md2_escape(text: str | int | float) -> str:
    """Escape arbitrary text so it can safely appear in a MarkdownV2 message."""
    return _MD_V2_RE.sub(r"\\\1", str(text))


def vietqr_url(amount: int | float, transfer_content: str) -> str:
    """Build a VietQR image URL using the public img.vietqr.io service.

    Returns a direct PNG URL that can be sent as a Telegram photo.
    Template 'compact2' shows QR + bank info in a clean card.
    """
    bank_id = settings.bank_id or "VCB"
    account_no = settings.bank_account_number
    account_name = urllib.parse.quote(settings.bank_account_holder)
    info = urllib.parse.quote(transfer_content)
    return (
        f"https://img.vietqr.io/image/{bank_id}-{account_no}-compact2.png"
        f"?amount={int(amount)}&addInfo={info}&accountName={account_name}"
    )


