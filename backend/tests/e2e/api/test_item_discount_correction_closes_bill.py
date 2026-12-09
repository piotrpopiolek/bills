"""Adding an item discount via PATCH keeps shelf price and closes the receipt."""

from decimal import Decimal

import tests.orm  # noqa: F401
from httpx import AsyncClient
from tests.fakes import install_silent_models
from tests.support import access_token_for

from src.bill_items.models import BillItem, VerificationSource
from src.bills.models import Bill, ProcessingStatus

EXTERNAL_ID = 8_100_002_202


async def test_user_discount_correction_closes_bill_139_shape(
    api_client: AsyncClient, db_session, owned, monkeypatch
) -> None:
    embedder = install_silent_models(monkeypatch)
    user = await owned(EXTERNAL_ID)
    bill = Bill(
        user_id=user.id,
        status=ProcessingStatus.TO_VERIFY,
        total_amount=Decimal("86.54"),
    )
    db_session.add(bill)
    await db_session.flush()

    butter = BillItem(
        bill_id=bill.id,
        quantity=Decimal("2"),
        unit_price=Decimal("5.99"),
        discount_amount=Decimal("0.00"),
        total_price=Decimal("11.98"),
        original_text="MASLO EKSTRA 200G C",
        is_verified=True,
        verification_source=VerificationSource.USER,
    )
    rest = BillItem(
        bill_id=bill.id,
        quantity=Decimal("1"),
        unit_price=Decimal("77.56"),
        discount_amount=Decimal("0.00"),
        total_price=Decimal("77.56"),
        original_text="POZOSTALE ZAKUPY",
        is_verified=True,
        verification_source=VerificationSource.USER,
    )
    db_session.add_all([butter, rest])
    await db_session.commit()
    await db_session.refresh(butter)
    bill_id = bill.id
    butter_id = butter.id

    headers = {"Authorization": f"Bearer {access_token_for(db_session, user)}"}
    response = await api_client.patch(
        f"/api/bills/{bill_id}/items/{butter_id}",
        headers=headers,
        json={"discount_amount": 3.0, "total_price": 8.98},
    )
    assert response.status_code == 200
    body = response.json()
    assert Decimal(body["unit_price"]) == Decimal("5.99")
    assert Decimal(body["discount_amount"]) == Decimal("3.00")
    assert Decimal(body["total_price"]) == Decimal("8.98")
    assert embedder.calls == []

    db_session.expire_all()
    updated_bill = await db_session.get(Bill, bill_id)
    assert updated_bill is not None
    assert updated_bill.status == ProcessingStatus.COMPLETED
