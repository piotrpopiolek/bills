"""Item discounts persist with regular unit price, paid total, and accurate reports."""

from datetime import UTC, datetime
from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import select
from tests.support import insert_pending_bill, processor_for, quoted_shop_name

from src.bill_items.models import BillItem
from src.bills.models import ProcessingStatus
from src.ocr.schemas import OCRItem, OCRReceiptData
from src.reports.services import ReportService

EXTERNAL_ID = 8_100_001_607


async def test_item_discount_persists_closes_bill_and_reports_paid_total(
    db_session, owned
) -> None:
    user = await owned(EXTERNAL_ID)
    bill = await insert_pending_bill(db_session, user.id)
    purchase_date = datetime(2026, 2, 14, 10, 30, tzinfo=UTC)
    receipt = OCRReceiptData(
        shop_name=quoted_shop_name(EXTERNAL_ID),
        date=purchase_date,
        total_amount=Decimal("86.54"),
        printed_discounts_total=Decimal("3.00"),
        items=[
            OCRItem(
                name="MASLO EKSTRA 200G C",
                quantity=Decimal("2"),
                unit_price=Decimal("5.99"),
                discount_amount=Decimal("3.00"),
                total_price=Decimal("8.98"),
                confidence_score=1.0,
            ),
            OCRItem(
                name="POZOSTALE ZAKUPY",
                quantity=Decimal("1"),
                unit_price=Decimal("77.56"),
                discount_amount=Decimal("0.00"),
                total_price=Decimal("77.56"),
                confidence_score=1.0,
            ),
        ],
    )
    assert receipt.requires_verification is False
    processor = processor_for(db_session, receipt=receipt)

    await processor.process_receipt(bill.id)

    await db_session.refresh(bill)
    assert bill.status == ProcessingStatus.COMPLETED
    assert bill.total_amount == Decimal("86.54")

    items = list(
        await db_session.scalars(
            select(BillItem).where(BillItem.bill_id == bill.id).order_by(BillItem.id)
        )
    )
    assert len(items) == 2
    butter = items[0]
    assert butter.quantity == Decimal("2")
    assert butter.unit_price == Decimal("5.99")
    assert butter.discount_amount == Decimal("3.00")
    assert butter.total_price == Decimal("8.98")

    report = await ReportService(db_session).get_daily_report(
        user.id, purchase_date.date()
    )
    assert report.total_amount == Decimal("86.54")
    assert report.bills_count == 1
