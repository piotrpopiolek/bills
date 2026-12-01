"""A shop name and a receipt date are stored without calling a model."""

from datetime import UTC, datetime
from decimal import Decimal

import tests.orm  # noqa: F401
from httpx import AsyncClient
from tests.fakes import install_silent_models
from tests.support import access_token_for

from src.bills.models import Bill, ProcessingStatus
from src.shops.models import Shop

EXTERNAL_ID = 8_100_002_401
SHOP_NAME = '"SKLEP QA 8100002401" S.A.'
NORMALIZED_SHOP = "sklep qa 8100002401 s.a."
RECEIPT_DATE = "2026-03-03T08:00:00Z"


async def test_shop_name_and_date_persist_without_a_model(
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

    response = await api_client.patch(
        f"/api/bills/{bill_id}",
        headers=headers,
        json={"shop_name": SHOP_NAME, "bill_date": RECEIPT_DATE},
    )

    assert response.status_code == 200
    db_session.expire_all()
    stored = await db_session.get(Bill, bill_id)
    assert stored is not None
    assert stored.bill_date == datetime(2026, 3, 3, 8, 0, tzinfo=UTC)
    shop = await db_session.get(Shop, stored.shop_id)
    assert shop is not None
    assert shop.name == NORMALIZED_SHOP
    assert embedder.calls == []
