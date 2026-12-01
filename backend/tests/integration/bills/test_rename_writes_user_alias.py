"""Renaming a line stores an alias and marks the line as the user's correction."""

from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import delete, select
from tests.fakes import install_silent_models

from src.bill_items.models import BillItem, VerificationSource
from src.bills.correction import ReceiptCorrection
from src.bills.models import Bill, ProcessingStatus
from src.product_index_aliases.models import ProductIndexAlias
from src.product_indexes.models import ProductIndex
from src.product_indexes.normalization import normalize_product_name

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
        alias = await db_session.scalar(
            select(ProductIndexAlias).where(
                ProductIndexAlias.raw_name == normalize_product_name(RECEIPT_WORDING)
            )
        )
        product = await db_session.get(ProductIndex, item.index_id)

        assert item.verification_source == VerificationSource.USER
        assert item.is_verified is True
        assert product is not None
        assert product.name == CHOSEN_NAME
        assert alias is not None
        assert alias.user_id == user.id
        assert alias.index_id == product.id
        assert embedder.calls == [CHOSEN_NAME]
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductIndexAlias).where(
                ProductIndexAlias.raw_name == normalize_product_name(RECEIPT_WORDING)
            )
        )
        await db_session.execute(
            delete(ProductIndex).where(ProductIndex.name == CHOSEN_NAME)
        )
        await db_session.commit()
