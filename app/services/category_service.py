"""CRUD helpers for product categories."""
from __future__ import annotations

from typing import Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Category, Product


def list_categories(db: Session) -> Sequence[Category]:
    return db.query(Category).order_by(Category.sort_order, Category.id).all()


def get_category(db: Session, cid: int) -> Optional[Category]:
    return db.get(Category, cid)


def create_category(db: Session, name: str, sort_order: int = 0) -> Category:
    cat = Category(name=name.strip(), sort_order=sort_order)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def rename_category(db: Session, cat: Category, new_name: str) -> Category:
    cat.name = new_name.strip()
    db.commit()
    return cat


def delete_category(db: Session, cat: Category) -> None:
    """Detach all products from the category, then delete it."""
    db.query(Product).filter(Product.category_id == cat.id).update(
        {Product.category_id: None}, synchronize_session=False
    )
    db.delete(cat)
    db.commit()


def assign_product(db: Session, product: Product, cat_id: Optional[int]) -> Product:
    product.category_id = cat_id
    db.commit()
    return product


def count_active_products_per_category(db: Session) -> dict[Optional[int], int]:
    """Return {category_id_or_None: count_of_active_products}."""
    rows = (
        db.query(Product.category_id, func.count(Product.id))
        .filter(Product.is_active.is_(True), Product.is_deleted.is_(False))
        .group_by(Product.category_id)
        .all()
    )
    return {cid: cnt for cid, cnt in rows}

