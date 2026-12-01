"""A 5–20% gap between line totals and the receipt total stays for review."""

from decimal import Decimal

import tests.orm  # noqa: F401
from tests.support import (
    insert_pending_bill,
    processor_for,
    quoted_shop_name,
)

from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData

EXTERNAL_ID = 8_100_001_603


async def test_sum_mismatch_marks_the_receipt_to_verify(db_session, owned) -> None:
    user = await owned(EXTERNAL_ID)
    bill = await insert_pending_bill(db_session, user.id)
    receipt = OCRReceiptData(
        shop_name=quoted_shop_name(EXTERNAL_ID),
        total_amount=Decimal("100.00"),
        items=[
            OCRItem(
                name="MLEKO 3.2%",
                quantity=Decimal("1"),
                unit_price=Decimal("90.00"),
                total_price=Decimal("90.00"),
                confidence_score=1.0,
            )
        ],
    )
    assert receipt.requires_verification is True
    processor = processor_for(db_session, receipt=receipt)

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.TO_VERIFY
