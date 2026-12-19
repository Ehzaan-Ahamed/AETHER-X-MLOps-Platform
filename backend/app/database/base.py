"""Declarative base shared by every ORM model."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase


def utcnow() -> datetime:
    """Naive UTC timestamp.

    Naive on purpose: SQLite (used for tests / zero-setup demos) drops tzinfo,
    so every row is stored the same way in both databases and comparisons
    between Python values and column values never raise.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass
