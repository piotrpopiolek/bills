"""ensure_pending finds one pending row and does not count as a user confirmation."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.product_candidates.models import ProductCandidate
from src.product_candidates.services import ProductCandidateService


@pytest.mark.asyncio
async def test_ensure_pending_creates_with_zero_confirmations() -> None:
    session = MagicMock()
    session.scalar = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.flush = AsyncMock()
    service = ProductCandidateService(session)

    candidate = await service.ensure_pending("kiwi kosz 1kg c", category_id=18)

    assert isinstance(candidate, ProductCandidate)
    assert candidate.representative_name == "kiwi kosz 1kg c"
    assert candidate.user_confirmations == 0
    assert candidate.category_id == 18
    session.add.assert_called_once_with(candidate)
    session.flush.assert_awaited()


@pytest.mark.asyncio
async def test_ensure_pending_reuses_existing_row() -> None:
    existing = ProductCandidate(
        representative_name="kiwi kosz 1kg c",
        user_confirmations=2,
        status="pending",
    )
    session = MagicMock()
    session.scalar = AsyncMock(return_value=existing)
    session.add = MagicMock()
    session.flush = AsyncMock()
    service = ProductCandidateService(session)

    candidate = await service.ensure_pending("kiwi kosz 1kg c")

    assert candidate is existing
    assert candidate.user_confirmations == 2
    session.add.assert_not_called()
