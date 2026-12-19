"""Schema creation + first-run bootstrap (roles, admin user, demo flag)."""
from __future__ import annotations

import os

from sqlalchemy import inspect, select

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models import User

logger = get_logger(__name__)


def create_schema() -> None:
    """Create all tables that do not exist yet (Alembic owns production migrations)."""
    Base.metadata.create_all(bind=engine)


def tables_present() -> list[str]:
    return inspect(engine).get_table_names()


def bootstrap_admin() -> None:
    """Create the initial administrator from env vars if no user exists yet."""
    email = os.getenv("ADMIN_EMAIL", "admin@aetherx.ai").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "Admin@12345")
    with SessionLocal() as db:
        existing = db.scalar(select(User).limit(1))
        if existing:
            return
        admin = User(
            email=email,
            full_name="AETHER-X Administrator",
            hashed_password=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        logger.info("Bootstrap administrator created: %s", email)


def init_database() -> None:
    settings.ensure_dirs()
    create_schema()
    bootstrap_admin()
    logger.info("Database ready at %s", settings.DATABASE_URL)
