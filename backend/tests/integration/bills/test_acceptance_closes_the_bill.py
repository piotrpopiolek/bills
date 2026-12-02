"""Saving the last open line closes the receipt when the sums match."""

from decimal import Decimal

import tests.orm  # noqa: F401

from src.bill_items.models import BillItem, VerificationSource
from src.bills.correction import ReceiptCorrection
from src.bills.models import Bill, ProcessingStatus

EXTERNAL_ID = 8_100_002_140


async def test_accepted_lines_with_a_matching_sum_complete_the_bill(
    db_session, owned
) -> None:
    user = await owned(EXTERNAL_ID)
    bill = Bill(
        user_id=user.id,
        status=ProcessingStatus.TO_VERIFY,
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
        original_text="MLEKO QA 8100002140",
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
        quantity=None,
        unit_price=None,
        total_price=None,
    )

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.COMPLETED
