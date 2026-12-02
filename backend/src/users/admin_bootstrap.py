"""Give the first account catalog access when nobody is an administrator yet."""

import logging

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.users.models import User

logger = logging.getLogger(__name__)

_BOOTSTRAP_ADMIN_LOCK = 4_000_000_003


async def grant_admin_when_missing(session: AsyncSession, user: User) -> None:
    """The earliest authenticated account may edit the catalog until one admin exists."""
    if user.is_admin:
        return
    await session.execute(
        text("SELECT pg_advisory_lock(CAST(:key AS bigint))"),
        {"key": _BOOTSTRAP_ADMIN_LOCK},
    )
    try:
        admin_id = await session.scalar(
            select(User.id).where(User.is_admin.is_(True)).limit(1)
        )
        if admin_id is not None:
            return
        user.is_admin = True
        await session.commit()
        logger.info(
            "Konto %s dostało uprawnienia administratora, bo nie było żadnego.",
            user.id,
        )
    finally:
        await session.execute(
            text("SELECT pg_advisory_unlock(CAST(:key AS bigint))"),
            {"key": _BOOTSTRAP_ADMIN_LOCK},
        )
