"""Product CRUD."""
from __future__ import annotations

from decimal import Decimal
from typing import List

from sqlalchemy.orm import Session

from ..models import Product, ProductItem


def list_active_products(db: Session) -> List[Product]:
    return (
        db.query(Product)
        .filter(Product.is_active.is_(True), Product.is_deleted.is_(False))
        .order_by(Product.id.asc())
        .all()
    )


def list_active_by_category(db: Session, category_id: int | None) -> List[Product]:
    """If category_id is None, return active products with NO category."""
    q = db.query(Product).filter(
        Product.is_active.is_(True), Product.is_deleted.is_(False)
    )
    if category_id is None:
        q = q.filter(Product.category_id.is_(None))
    else:
        q = q.filter(Product.category_id == category_id)
    return q.order_by(Product.id.asc()).all()


def list_all_products(db: Session) -> List[Product]:
    return (
        db.query(Product)
        .filter(Product.is_deleted.is_(False))
        .order_by(Product.id.asc())
        .all()
    )


def get_product(db: Session, product_id: int) -> Product | None:
    return db.query(Product).filter(Product.id == product_id).one_or_none()


def create_product(
    db: Session,
    name: str,
    description: str,
    price: Decimal,
    max_buy_quantity: int,
    items_raw: str,
) -> Product:
    product = Product(
        name=name.strip(),
        description=description.strip(),
        price=price,
        max_buy_quantity=max_buy_quantity,
        stock_count=0,
        is_active=True,
    )
    db.add(product)
    db.flush()
    add_stock(db, product, items_raw, commit=False)
    db.commit()
    db.refresh(product)
    return product


def add_stock(db: Session, product: Product, items_raw: str, commit: bool = True) -> int:
    """Append new deliverable items (one per line). Returns added count."""
    added = 0
    for raw in (items_raw or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        db.add(ProductItem(product_id=product.id, content=line, status="available"))
        added += 1
    if added:
        product.stock_count = product.stock_count + added
    if commit:
        db.commit()
    return added


def soft_delete(db: Session, product: Product) -> None:
    product.is_deleted = True
    product.is_active = False
    db.commit()


def toggle_active(db: Session, product: Product) -> None:
    product.is_active = not product.is_active
    db.commit()

