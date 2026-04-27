"""Order lifecycle: create, deliver, confirm, cancel.

The critical correctness rules:
- Stock deduction and item assignment must be atomic so two concurrent buyers
  cannot receive the same product_item.
- Items already sold are never re-delivered.
- All side-effects (balance change, stock change, item assignment) happen in a
  single DB transaction.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Tuple

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..models import Order, OrderItem, Product, ProductItem, User
from . import balance_service


class OrderError(Exception):
    pass


def create_pending_order(
    db: Session,
    user: User,
    product: Product,
    quantity: int,
    payment_method: str,
) -> Order:
    if quantity <= 0:
        raise OrderError("Số lượng phải lớn hơn 0.")
    if quantity > product.max_buy_quantity:
        raise OrderError(f"Vượt quá giới hạn mỗi lần ({product.max_buy_quantity}).")
    if product.stock_count < quantity:
        raise OrderError("Không đủ hàng trong kho.")
    if not product.is_active or product.is_deleted:
        raise OrderError("Sản phẩm không còn được bán.")

    total = Decimal(str(product.price)) * Decimal(quantity)
    order = Order(
        user_id=user.id,
        product_id=product.id,
        quantity=quantity,
        total_amount=total,
        payment_method=payment_method,
        status="pending",
    )
    db.add(order)
    db.flush()
    order.bank_code = f"DH{order.id}_{user.telegram_id}"
    db.commit()
    db.refresh(order)
    return order


def _claim_items(db: Session, product_id: int, quantity: int, order_id: int) -> List[ProductItem]:
    """Atomically claim `quantity` available items for the given order.

    Uses a guarded UPDATE-then-SELECT pattern that works on both SQLite and
    PostgreSQL without requiring SELECT FOR UPDATE.
    """
    available = (
        db.query(ProductItem.id)
        .filter(ProductItem.product_id == product_id, ProductItem.status == "available")
        .order_by(ProductItem.id.asc())
        .limit(quantity)
        .all()
    )
    ids = [row[0] for row in available]
    if len(ids) < quantity:
        raise OrderError("Không đủ hàng trong kho (race).")

    # Conditional update: only flips rows that are still 'available'
    result = db.execute(
        update(ProductItem)
        .where(ProductItem.id.in_(ids), ProductItem.status == "available")
        .values(status="sold", sold_order_id=order_id, sold_at=datetime.utcnow())
    )
    if result.rowcount != quantity:
        # Another transaction grabbed some of these rows; abort safely.
        db.rollback()
        raise OrderError("Có người vừa mua trước, vui lòng thử lại.")

    items = db.query(ProductItem).filter(ProductItem.id.in_(ids)).all()
    return items


def _deliver(db: Session, order: Order, items: List[ProductItem]) -> List[str]:
    contents: List[str] = []
    for item in items:
        db.add(OrderItem(order_id=order.id, product_item_id=item.id, content=item.content))
        contents.append(item.content)
    # Decrement product stock counter
    product = db.query(Product).filter(Product.id == order.product_id).one()
    product.stock_count = max(0, product.stock_count - order.quantity)
    order.status = "delivered"
    order.paid_at = datetime.utcnow()
    return contents


def pay_with_balance(db: Session, user: User, order: Order) -> Tuple[Order, List[str]]:
    if order.status != "pending":
        raise OrderError("Đơn hàng không ở trạng thái chờ thanh toán.")
    try:
        ok = balance_service.deduct_balance(
            db, user, Decimal(str(order.total_amount)),
            tx_type="purchase", note=f"Order #{order.id}",
        )
        if not ok:
            raise OrderError("Số dư không đủ. Vui lòng nạp thêm tiền.")

        items = _claim_items(db, order.product_id, order.quantity, order.id)
        contents = _deliver(db, order, items)
        db.commit()
        return order, contents
    except Exception:
        db.rollback()
        raise


def confirm_bank_payment(db: Session, order: Order) -> Tuple[Order, List[str]]:
    """Admin manually confirms a bank-transfer order."""
    if order.status != "pending":
        raise OrderError("Đơn không ở trạng thái pending.")
    if order.payment_method != "bank_transfer":
        raise OrderError("Đơn này không phải chuyển khoản.")
    try:
        items = _claim_items(db, order.product_id, order.quantity, order.id)
        contents = _deliver(db, order, items)
        order.status = "delivered"  # delivered implies paid
        db.commit()
        return order, contents
    except Exception:
        db.rollback()
        raise


def cancel_order(db: Session, order: Order) -> None:
    if order.status not in ("pending",):
        raise OrderError("Chỉ hủy được đơn pending.")
    order.status = "cancelled"
    db.commit()


def list_user_orders(db: Session, user: User, limit: int = 20):
    return (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.id.desc())
        .limit(limit)
        .all()
    )


def list_recent_orders(db: Session, limit: int = 30):
    return db.query(Order).order_by(Order.id.desc()).limit(limit).all()

