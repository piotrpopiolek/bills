"""A new accepted name is a candidate until three confirmations make a product."""

from decimal import Decimal

import tests.orm  # noqa: F401
from sqlalchemy import delete, func, select
from tests.fakes import install_silent_models

from src.bill_items.models import BillItem, VerificationSource
from src.bills.correction import ReceiptCorrection
from src.bills.models import Bill, ProcessingStatus
from src.product_candidates.models import ProductCandidate
from src.product_index_aliases.models import ProductIndexAlias
from src.product_indexes.models import ProductIndex
from src.product_indexes.normalization import normalize_product_name

EXTERNAL_ID = 8_100_002_301
RECEIPT_WORDING = "MLEKO UHT QA 8100002301"
CHOSEN_NAME = "mleko zbiorcze qa 8100002301"
THIRD_NAME = "mleko zbiorcze qa 8100002302"
KNOWN_NAME = "ser znany qa 8100002301"


def _item(bill_id: int, wording: str) -> BillItem:
    return BillItem(
        bill_id=bill_id,
        quantity=Decimal("1"),
        unit_price=Decimal("10.00"),
        total_price=Decimal("10.00"),
        original_text=wording,
        is_verified=False,
        verification_source=VerificationSource.AUTO,
    )


async def _bill(db_session, user_id: int) -> Bill:
    bill = Bill(
        user_id=user_id,
        status=ProcessingStatus.COMPLETED,
        total_amount=Decimal("10.00"),
    )
    db_session.add(bill)
    await db_session.commit()
    await db_session.refresh(bill)
    return bill


async def test_first_acceptance_writes_a_candidate_not_a_product(
    db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    user = await owned(EXTERNAL_ID)
    bill = await _bill(db_session, user.id)
    item = _item(bill.id, RECEIPT_WORDING)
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

        assert item.original_text == RECEIPT_WORDING
        assert item.candidate_id == candidate.id if candidate else None
        assert candidate is not None
        assert candidate.status == "pending"
        assert candidate.user_confirmations == 1
        assert item.index_id is None
        assert product is None
        assert embedder.calls == []
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductCandidate).where(
                ProductCandidate.representative_name == CHOSEN_NAME
            )
        )
        await db_session.commit()


async def test_third_confirmation_creates_the_product(
    db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    user = await owned(EXTERNAL_ID + 1)
    bill = await _bill(db_session, user.id)
    wordings = [f"{RECEIPT_WORDING} {suffix}" for suffix in ("a", "b", "c")]
    items = [_item(bill.id, wording) for wording in wordings]
    db_session.add_all(items)
    await db_session.commit()
    for row in items:
        await db_session.refresh(row)

    try:
        correction = ReceiptCorrection(db_session)
        for row in items:
            await correction.save_item(
                bill_id=bill.id,
                item_id=row.id,
                user_id=user.id,
                name=THIRD_NAME,
                quantity=None,
                unit_price=None,
                total_price=None,
            )
        db_session.expire_all()
        product = await db_session.scalar(
            select(ProductIndex).where(ProductIndex.name == THIRD_NAME)
        )
        candidate = await db_session.scalar(
            select(ProductCandidate).where(
                ProductCandidate.representative_name == THIRD_NAME
            )
        )
        aliases = list(
            await db_session.scalars(
                select(ProductIndexAlias).where(
                    ProductIndexAlias.index_id == (product.id if product else 0)
                )
            )
        )
        linked = await db_session.scalar(
            select(func.count())
            .select_from(BillItem)
            .where(BillItem.index_id == (product.id if product else 0))
        )

        assert product is not None
        assert candidate is not None
        assert candidate.status == "approved"
        assert candidate.user_confirmations == 3
        assert linked == 3
        assert {alias.raw_name for alias in aliases} == {
            normalize_product_name(wording) for wording in wordings
        }
        assert embedder.calls == [THIRD_NAME]
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductIndexAlias).where(
                ProductIndexAlias.raw_name.in_(
                    [normalize_product_name(wording) for wording in wordings]
                )
            )
        )
        await db_session.execute(
            delete(BillItem).where(BillItem.original_text.in_(wordings))
        )
        await db_session.execute(
            delete(ProductCandidate).where(
                ProductCandidate.representative_name == THIRD_NAME
            )
        )
        await db_session.execute(
            delete(ProductIndex).where(ProductIndex.name == THIRD_NAME)
        )
        await db_session.commit()


async def test_known_catalog_name_links_without_a_new_candidate(
    db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    user = await owned(EXTERNAL_ID + 2)
    bill = await _bill(db_session, user.id)
    product = ProductIndex(name=KNOWN_NAME)
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    item = _item(bill.id, RECEIPT_WORDING)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    try:
        await ReceiptCorrection(db_session).save_item(
            bill_id=bill.id,
            item_id=item.id,
            user_id=user.id,
            name=KNOWN_NAME,
            quantity=None,
            unit_price=None,
            total_price=None,
        )
        await db_session.refresh(item)
        alias = await db_session.scalar(
            select(ProductIndexAlias).where(
                ProductIndexAlias.raw_name == RECEIPT_WORDING.lower()
            )
        )
        candidates = await db_session.scalar(
            select(func.count())
            .select_from(ProductCandidate)
            .where(ProductCandidate.representative_name == KNOWN_NAME)
        )

        assert item.index_id == product.id
        assert item.candidate_id is None
        assert alias is not None
        assert alias.index_id == product.id
        assert candidates == 0
        assert embedder.calls == []
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductIndexAlias).where(
                ProductIndexAlias.raw_name == RECEIPT_WORDING.lower()
            )
        )
        await db_session.execute(
            delete(ProductIndex).where(ProductIndex.name == KNOWN_NAME)
        )
        await db_session.commit()
