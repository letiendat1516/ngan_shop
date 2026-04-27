"""User management helpers."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import User


def get_or_create_user(db: Session, telegram_id: int, username: str | None) -> User:
    user = db.query(User).filter(User.telegram_id == telegram_id).one_or_none()
    if user is None:
        user = User(telegram_id=telegram_id, username=username or "", balance=0)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif username and user.username != username:
        user.username = username
        db.commit()
    return user


def get_user_by_telegram(db: Session, telegram_id: int) -> User | None:
    return db.query(User).filter(User.telegram_id == telegram_id).one_or_none()


def set_language(db: Session, user: User, lang: str) -> User:
    user.language = lang
    db.commit()
    return user


def get_language(db: Session, telegram_id: int) -> str:
    """Resolve user's saved language. Returns 'vi' as default."""
    u = get_user_by_telegram(db, telegram_id)
    return (u.language if u else "vi") or "vi"


def set_banned(db: Session, user: User, banned: bool) -> User:
    user.is_banned = banned
    db.commit()
    return user


