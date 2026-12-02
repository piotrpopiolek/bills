"""A line that fails to save keeps the receipt open."""

from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import func, select
from tests.support import insert_pending_bill, processor_for, quoted_shop_name

from src.bill_items.models import BillItem
from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData

EXTERNAL_ID = 8_100_001_606


async def test_a_failed_item_save_marks_the_receipt_to_verify(
    db_session, owned
) -> None:
    user = await owned(EXTERNAL_ID)
    bill = await insert_pending_bill(db_session, user.id)
    receipt = OCRReceiptData(
        shop_name=quoted_shop_name(EXTERNAL_ID),
        total_amount=Decimal("10.00"),
        items=[
            OCRItem(
                name="MLEKO 3.2%",
                quantity=Decimal("1"),
                unit_price=Decimal("10.00"),
                total_price=Decimal("10.00"),
                confidence_score=1.0,
            ),
            OCRItem(
                name="REKLAMOWKA",
                quantity=Decimal("1"),
                unit_price=Decimal("0.00"),
                total_price=Decimal("0.00"),
                confidence_score=1.0,
            ),
        ],
    )
    assert receipt.requires_verification is False
    processor = processor_for(db_session, receipt=receipt)
    original_create = processor.bill_item_service.create
    calls = 0

    async def fail_the_second_line(data, *, commit: bool = True):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("zapis pozycji")
        return await original_create(data, commit=commit)

    processor.bill_item_service.create = fail_the_second_line  # type: ignore[method-assign]

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    stored = await db_session.scalar(
        select(func.count()).select_from(BillItem).where(BillItem.bill_id == bill.id)
    )
    assert bill.status == ProcessingStatus.TO_VERIFY
    assert stored == 1
