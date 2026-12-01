"""A dropped OCR line keeps the receipt for review."""

from decimal import Decimal

import tests.orm  # noqa: F401
from tests.support import insert_pending_bill, processor_for, quoted_shop_name

from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData
from src.processing.service import BillsProcessorService

EXTERNAL_ID = 8_100_001_605


async def test_fewer_lines_than_ocr_marks_the_receipt_to_verify(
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

    async def drop_the_second_line(
        ocr_items,
        shop_id=None,
        shop_name=None,
        user_id=None,
    ):
        return await BillsProcessorService._normalize_items(
            processor,
            ocr_items[:1],
            shop_id=shop_id,
            shop_name=shop_name,
            user_id=user_id,
        )

    processor._normalize_items = drop_the_second_line

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.TO_VERIFY
