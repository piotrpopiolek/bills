"""Unknown OCR lines store the same standardized name that an edit would use."""

from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from tests.support import insert_pending_bill, processor_for, quoted_shop_name

from src.bill_items.models import BillItem
from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData
from src.product_candidates.models import ProductCandidate
from src.product_indexes.normalization import normalize_product_name

EXTERNAL_ID = 8_100_001_605
RAW_NAME = "KIWI KOSZ, 1KG C"


async def test_unknown_item_gets_standardized_candidate_name(db_session, owned) -> None:
    user = await owned(EXTERNAL_ID)
    bill = await insert_pending_bill(db_session, user.id)
    receipt = OCRReceiptData(
        shop_name=quoted_shop_name(EXTERNAL_ID),
        total_amount=Decimal("8.99"),
        items=[
            OCRItem(
                name=RAW_NAME,
                quantity=Decimal("1"),
                unit_price=Decimal("8.99"),
                total_price=Decimal("8.99"),
                confidence_score=0.6,
            )
        ],
    )
    processor = processor_for(db_session, receipt=receipt)

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.TO_VERIFY
    item = await db_session.scalar(
        select(BillItem)
        .where(BillItem.bill_id == bill.id)
        .options(selectinload(BillItem.candidate))
    )
    assert item is not None
    assert item.original_text == RAW_NAME
    assert item.index_id is None
    assert item.candidate_id is not None
    assert item.candidate is not None
    expected = normalize_product_name(RAW_NAME)
    assert item.candidate.representative_name == expected
    assert expected == "kiwi kosz 1kg c"
    candidate = await db_session.get(ProductCandidate, item.candidate_id)
    assert candidate is not None
    assert candidate.user_confirmations == 0
