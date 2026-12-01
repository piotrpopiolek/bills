"""A line that fails normalization is kept and the receipt stays for review."""

from decimal import Decimal
from unittest.mock import AsyncMock

import tests.orm  # noqa: F401
from sqlalchemy import select
from tests.support import insert_pending_bill, processor_for, quoted_shop_name

from src.bill_items.models import BillItem
from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData

EXTERNAL_ID = 8_100_001_604


async def test_failed_normalize_keeps_the_line_for_review(db_session, owned) -> None:
    user = await owned(EXTERNAL_ID)
    bill = await insert_pending_bill(db_session, user.id)
    receipt = OCRReceiptData(
        shop_name=quoted_shop_name(EXTERNAL_ID),
        total_amount=Decimal("10.00"),
        items=[
            OCRItem(
                name="MLEKO 3.2%",
                quantity=Decimal("1"),
                unit_price=Decimal("5.00"),
                total_price=Decimal("5.00"),
                confidence_score=1.0,
            ),
            OCRItem(
                name="CHLEB",
                quantity=Decimal("1"),
                unit_price=Decimal("5.00"),
                total_price=Decimal("5.00"),
                confidence_score=1.0,
            ),
        ],
    )
    assert receipt.requires_verification is False
    processor = processor_for(db_session, receipt=receipt)
    successful = processor.ai_service.normalize_item

    async def normalize_item(ocr_item, **kwargs):
        if ocr_item.name == "CHLEB":
            raise RuntimeError("model down")
        return await successful(ocr_item, **kwargs)

    processor.ai_service.normalize_item = AsyncMock(side_effect=normalize_item)

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.TO_VERIFY
    items = list(
        await db_session.scalars(select(BillItem).where(BillItem.bill_id == bill.id))
    )
    by_text = {item.original_text: item for item in items}
    assert set(by_text) == {"MLEKO 3.2%", "CHLEB"}
    assert by_text["CHLEB"].is_verified is False
