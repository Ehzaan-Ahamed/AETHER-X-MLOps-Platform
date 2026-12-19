"""Initial AETHER-X schema (12 tables).

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01

This baseline migration materialises the full ORM schema. Later changes should
be generated with `alembic revision --autogenerate -m "describe change"`.
"""
from __future__ import annotations

from alembic import op

from app.database.base import Base
from app import models  # noqa: F401 - ensure every table is registered

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
