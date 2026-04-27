"""Seed sample data for local testing.

Run:  python seed.py
"""
from __future__ import annotations

from decimal import Decimal

from app.database import init_db, get_session
from app.services import product_service


SAMPLE_PRODUCTS = [
    {
        "name": "Sample E-book Pack",
        "description": "Bộ ebook hợp pháp do shop sở hữu bản quyền phân phối.",
        "price": Decimal("50000"),
        "max_buy_quantity": 5,
        "items_raw": "\n".join([
            "https://drive.example.com/ebook1|key-AAA|EN",
            "https://drive.example.com/ebook2|key-BBB|VN",
            "https://drive.example.com/ebook3|key-CCC|VN",
        ]),
    },
    {
        "name": "License Key - Tool X (1 năm)",
        "description": "Key bản quyền chính hãng cho Tool X, do shop là đại lý ủy quyền.",
        "price": Decimal("199000"),
        "max_buy_quantity": 3,
        "items_raw": "\n".join([
            "TOOLX-1111-AAAA-2222|note: 1 năm",
            "TOOLX-3333-BBBB-4444|note: 1 năm",
        ]),
    },
]


def main() -> None:
    init_db()
    with get_session() as db:
        for data in SAMPLE_PRODUCTS:
            p = product_service.create_product(db, **data)
            print(f"Created product #{p.id}: {p.name} (stock={p.stock_count})")


if __name__ == "__main__":
    main()

