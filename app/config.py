"""Application configuration loaded from .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Set

from dotenv import load_dotenv

load_dotenv(override=True)


def _parse_admin_ids(raw: str) -> List[int]:
    ids: List[int] = []
    for chunk in (raw or "").split(","):
        chunk = chunk.strip()
        if chunk.isdigit():
            n = int(chunk)
            if n not in ids:
                ids.append(n)
    return ids


@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    admin_ids: List[int] = field(default_factory=lambda: _parse_admin_ids(os.getenv("ADMIN_IDS", "")))
    bank_name: str = os.getenv("BANK_NAME", "")
    bank_id: str = os.getenv("BANK_ID", "")  # VietQR bank code e.g. VCB, TCB, MB...
    bank_account_number: str = os.getenv("BANK_ACCOUNT_NUMBER", "")
    bank_account_holder: str = os.getenv("BANK_ACCOUNT_HOLDER", "")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///bot_shop.db")
    support_contact: str = os.getenv("SUPPORT_CONTACT", "@support")
    default_max_buy_quantity: int = int(os.getenv("DEFAULT_MAX_BUY_QUANTITY", "10"))
    # Sieuthicode bank polling
    sieuthicode_api_url: str = os.getenv("SIEUTHICODE_API_URL", "")
    bank_poll_interval: int = int(os.getenv("BANK_POLL_INTERVAL", "30"))

    @property
    def primary_admin_id(self) -> int | None:
        """First admin ID, used for DM-based notifications (e.g. backups)."""
        return self.admin_ids[0] if self.admin_ids else None

    @property
    def admin_ids_set(self) -> Set[int]:
        """O(1) membership lookup."""
        return set(self.admin_ids)

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN is not set in .env")
        if not self.admin_ids:
            raise RuntimeError("ADMIN_IDS is empty - at least one admin is required")


settings = Settings()

