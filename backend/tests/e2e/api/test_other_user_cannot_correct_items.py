"""Another user cannot add, change, or delete a receipt line."""

from decimal import Decimal

import tests.orm  # noqa: F401
from httpx import AsyncClient
from sqlalchemy import select
from tests.fakes import install_silent_models
from tests.support import access_token_for

from src.bill_items.models import BillItem, VerificationSource
from src.bills.models import Bill, ProcessingStatus
from src.shops.models import Shop

OWNER_EXTERNAL_ID = 8_100_002_301
OTHER_EXTERNAL_ID = 8_100_002_302
ITEM_TEXT = "MLEKO QA 8100002301"


async def test_other_user_correction_is_forbidden_and_the_row_stays(
    api_client: AsyncClient, db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    owner = await owned(OWNER_EXTERNAL_ID)
    other = await owned(OTHER_EXTERNAL_ID)
    bill = Bill(
        user_id=owner.id,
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
        original_text=ITEM_TEXT,
        is_verified=False,
        verification_source=VerificationSource.AUTO,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    headers = {"Authorization": f"Bearer {access_token_for(db_session, other)}"}

    added = await api_client.post(
        f"/api/bills/{bill.id}/items",
        headers=headers,
        json={
            "name": "obca pozycja qa 8100002302",
            "quantity": 1,
            "unit_price": 1,
            "total_price": 1,
        },
    )
    changed = await api_client.patch(
        f"/api/bills/{bill.id}/items/{item.id}",
        headers=headers,
        json={"quantity": 9, "unit_price": 9, "total_price": 81},
    )
    removed = await api_client.delete(
        f"/api/bills/{bill.id}/items/{item.id}",
        headers=headers,
    )
    renamed_shop = await api_client.patch(
        f"/api/bills/{bill.id}",
        headers=headers,
        json={
            "shop_name": '"SKLEP QA 8100002302" S.A.',
            "bill_date": "2026-04-04T08:00:00Z",
        },
    )

    assert added.status_code == 403
    assert changed.status_code == 403
    assert removed.status_code == 403
    assert renamed_shop.status_code == 403
    await db_session.refresh(bill)
    await db_session.refresh(item)
    assert bill.shop_id is None
    assert bill.bill_date is None
    assert item.quantity == Decimal("1")
    assert item.unit_price == Decimal("10.00")
    assert item.verification_source == VerificationSource.AUTO
    assert embedder.calls == []
    foreign_shop = await db_session.scalar(
        select(Shop).where(Shop.name == "sklep qa 8100002302 s.a.")
    )
    assert foreign_shop is None
