"""POST, PATCH, and DELETE on a receipt line leave the expected rows."""

from decimal import Decimal

import tests.orm  # noqa: F401
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from tests.fakes import install_silent_models
from tests.support import access_token_for

from src.bill_items.models import BillItem, VerificationSource
from src.bills.models import Bill, ProcessingStatus
from src.product_candidates.models import ProductCandidate
from src.product_indexes.models import ProductIndex

EXTERNAL_ID = 8_100_002_201
ADDED_NAME = "pozycja qa 8100002201"
RENAMED_NAME = "mleko qa 8100002201"


async def test_owner_add_price_rename_and_delete_persist(
    api_client: AsyncClient, db_session, owned, monkeypatch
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
    bill_id = bill.id
    headers = {"Authorization": f"Bearer {access_token_for(db_session, user)}"}

    try:
        created = await api_client.post(
            f"/api/bills/{bill_id}/items",
            headers=headers,
            json={
                "name": ADDED_NAME,
                "quantity": 1,
                "unit_price": 4.5,
                "total_price": 4.5,
            },
        )
        assert created.status_code == 201
        item_id = created.json()["id"]
        db_session.expire_all()
        item = await db_session.get(BillItem, item_id)
        assert item is not None
        assert item.original_text == ADDED_NAME
        assert item.verification_source == VerificationSource.USER
        assert item.is_verified is True
        assert item.index_id is None
        assert item.candidate_id is not None
        assert embedder.calls == []

        embedder.calls.clear()
        priced = await api_client.patch(
            f"/api/bills/{bill_id}/items/{item_id}",
            headers=headers,
            json={"quantity": 2, "unit_price": 3.5, "total_price": 7},
        )
        assert priced.status_code == 200
        await db_session.refresh(item)
        assert item.quantity == Decimal("2")
        assert item.unit_price == Decimal("3.50")
        assert item.total_price == Decimal("7.00")
        assert item.verification_source == VerificationSource.USER
        assert embedder.calls == []

        renamed = await api_client.patch(
            f"/api/bills/{bill_id}/items/{item_id}",
            headers=headers,
            json={"name": RENAMED_NAME},
        )
        assert renamed.status_code == 200
        await db_session.refresh(item)
        renamed_candidate = await db_session.scalar(
            select(ProductCandidate).where(
                ProductCandidate.representative_name == RENAMED_NAME
            )
        )
        assert item.original_text == ADDED_NAME
        assert item.index_id is None
        assert renamed_candidate is not None
        assert renamed_candidate.status == "pending"
        assert embedder.calls == []

        removed = await api_client.delete(
            f"/api/bills/{bill_id}/items/{item_id}",
            headers=headers,
        )
        assert removed.status_code == 204
        db_session.expire_all()
        assert await db_session.get(BillItem, item_id) is None
        remaining = await db_session.scalar(
            select(func.count())
            .select_from(BillItem)
            .where(BillItem.bill_id == bill_id)
        )
        assert remaining == 0
    finally:
        await db_session.rollback()
        await db_session.execute(
            delete(ProductCandidate).where(
                ProductCandidate.representative_name.in_([ADDED_NAME, RENAMED_NAME])
            )
        )
        await db_session.execute(
            delete(ProductIndex).where(
                ProductIndex.name.in_([ADDED_NAME, RENAMED_NAME])
            )
        )
        await db_session.commit()
