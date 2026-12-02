"""The first accepted name is a candidate. The alias waits until the product exists."""

from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import delete, select
from tests.fakes import install_silent_models

from src.bill_items.models import BillItem, VerificationSource
from src.bills.correction import ReceiptCorrection
from src.bills.models import Bill, ProcessingStatus
from src.product_candidates.models import ProductCandidate
from src.product_indexes.models import ProductIndex

EXTERNAL_ID = 8_100_002_101
RECEIPT_WORDING = "MLEKO UHT QA 8100002101"
CHOSEN_NAME = "mleko 3.2% qa 8100002101"


async def test_rename_persists_alias_and_user_source(
    db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    user = await owned(EXTERNAL_ID)
    bill = Bill(
        user_id=user.id,
        status=ProcessingStatus.COMPLETED,
        total_amount=Decimal("10.00"),
    )
    db_session.add(bill)
    await db_session.commit()
    await db_session.refresh(bill)
    item = BillItem(
        bill_id=bill.id,
        quantity=Decimal("1"),
        unit_price=Decimal("10.00"),
        total_price=Decimal("10.00"),
        original_text=RECEIPT_WORDING,
        is_verified=False,
        verification_source=VerificationSource.AUTO,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    try:
        await ReceiptCorrection(db_session).save_item(
            bill_id=bill.id,
            item_id=item.id,
            user_id=user.id,
            name=CHOSEN_NAME,
            quantity=None,
            unit_price=None,
            total_price=None,
        )
        await db_session.refresh(item)
        candidate = await db_session.scalar(
            select(ProductCandidate).where(
                ProductCandidate.representative_name == CHOSEN_NAME
            )
        )
        product = await db_session.scalar(
            select(ProductIndex).where(ProductIndex.name == CHOSEN_NAME)
        )

        assert item.verification_source == VerificationSource.USER
        assert item.is_verified is True
        assert item.original_text == RECEIPT_WORDING
        assert candidate is not None
        assert item.candidate_id == candidate.id
        assert product is None
        assert embedder.calls == []
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductCandidate).where(
                ProductCandidate.representative_name == CHOSEN_NAME
            )
        )
        await db_session.execute(
            delete(ProductIndex).where(ProductIndex.name == CHOSEN_NAME)
        )
        await db_session.commit()
