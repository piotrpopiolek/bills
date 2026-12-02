"""Changing price and quantity updates the line and does not call a model."""

from decimal import Decimal

import tests.orm  # noqa: F401
from tests.fakes import install_silent_models

from src.bill_items.models import BillItem, VerificationSource
from src.bills.correction import ReceiptCorrection
from src.bills.models import Bill, ProcessingStatus

EXTERNAL_ID = 8_100_002_102


async def test_price_and_quantity_skip_the_model(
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
        original_text="MLEKO QA 8100002102",
        is_verified=False,
        verification_source=VerificationSource.AUTO,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    await ReceiptCorrection(db_session).save_item(
        bill_id=bill.id,
        item_id=item.id,
        user_id=user.id,
        name=None,
        quantity=Decimal("2"),
        unit_price=Decimal("3.50"),
        total_price=Decimal("7.00"),
    )

    await db_session.refresh(bill)
    await db_session.refresh(item)
    assert bill.status == ProcessingStatus.TO_VERIFY
    assert item.quantity == Decimal("2")
    assert item.unit_price == Decimal("3.50")
    assert item.total_price == Decimal("7.00")
    assert item.verification_source == VerificationSource.USER
    assert item.index_id is None
    assert embedder.calls == []
