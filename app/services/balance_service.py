"""Balance + balance transaction logging."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from ..models import BalanceTransaction, User


def add_balance(db: Session, user: User, amount: Decimal, tx_type: str, note: str = "") -> None:
    """Atomically increment balance and create a transaction log row.

    Caller is responsible for the surrounding transaction boundary.
    """
    user.balance = (Decimal(str(user.balance)) + Decimal(str(amount)))
    db.add(BalanceTransaction(user_id=user.id, amount=amount, type=tx_type, note=note))


def deduct_balance(db: Session, user: User, amount: Decimal, tx_type: str, note: str = "") -> bool:
    current = Decimal(str(user.balance))
    amt = Decimal(str(amount))
    if current < amt:
        return False
    user.balance = current - amt
    db.add(BalanceTransaction(user_id=user.id, amount=-amt, type=tx_type, note=note))
    return True

