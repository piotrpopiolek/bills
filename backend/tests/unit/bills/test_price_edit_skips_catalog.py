"""A price or quantity edit does not open the catalog."""

from decimal import Decimal
from types import SimpleNamespace

from src.bill_items.models import VerificationSource
from src.bill_items.schemas import BillItemUpdate
from src.bills.correction import ReceiptCorrection
from src.bills.models import ProcessingStatus


class _Session:
    async def get(self, _model: object, _key: int) -> SimpleNamespace:
        return SimpleNamespace(status=ProcessingStatus.PENDING, total_amount=None)

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


async def test_price_and_quantity_do_not_open_the_catalog() -> None:
    correction = ReceiptCorrection(_Session())  # type: ignore[arg-type]
    catalog: list[object] = []
    seen: dict[str, BillItemUpdate] = {}

    async def owned_item(
        _bill_id: int, _item_id: int, _user_id: int
    ) -> SimpleNamespace:
        return SimpleNamespace(
            bill_id=1,
            category_id=None,
            original_text="MLEKO UHT",
            index=SimpleNamespace(name="Mleko"),
        )

    async def create_or_get_existing(
        *_args: object, **_kwargs: object
    ) -> SimpleNamespace:
        catalog.append("index")
        return SimpleNamespace(id=7)

    async def upsert_alias(**_kwargs: object) -> None:
        catalog.append("alias")

    async def update(
        _item_id: int,
        data: BillItemUpdate,
        _user_id: int,
        *,
        commit: bool = True,
    ) -> str:
        del commit
        seen["data"] = data
        return "saved"

    correction._owned_item = owned_item  # type: ignore[method-assign]
    correction.indexes.create_or_get_existing = create_or_get_existing  # type: ignore[method-assign]
    correction.aliases.upsert_alias = upsert_alias  # type: ignore[method-assign]
    correction.items.update = update  # type: ignore[method-assign]

    await correction.save_item(
        bill_id=1,
        item_id=9,
        user_id=4,
        name=None,
        quantity=Decimal("2"),
        unit_price=Decimal("5.99"),
        discount_amount=Decimal("3.00"),
        total_price=Decimal("8.98"),
    )

    assert catalog == []
    written = seen["data"]
    assert written.quantity == Decimal("2")
    assert written.unit_price == Decimal("5.99")
    assert written.discount_amount == Decimal("3.00")
    assert written.total_price == Decimal("8.98")
    assert written.index_id is None
    assert written.verification_source == VerificationSource.USER
    assert written.is_verified is True


async def test_category_change_does_not_open_the_catalog() -> None:
    correction = ReceiptCorrection(_Session())  # type: ignore[arg-type]
    catalog: list[object] = []
    seen: dict[str, BillItemUpdate] = {}

    async def owned_item(
        _bill_id: int, _item_id: int, _user_id: int
    ) -> SimpleNamespace:
        return SimpleNamespace(
            bill_id=1,
            category_id=2,
            candidate_id=None,
            original_text="MLEKO UHT",
            index=SimpleNamespace(name="Mleko"),
        )

    async def require_category(_category_id: int) -> None:
        return None

    async def update(
        _item_id: int,
        data: BillItemUpdate,
        _user_id: int,
        *,
        commit: bool = True,
    ) -> str:
        del commit
        seen["data"] = data
        return "saved"

    correction._owned_item = owned_item  # type: ignore[method-assign]
    correction._require_category = require_category  # type: ignore[method-assign]
    correction.items.update = update  # type: ignore[method-assign]

    await correction.save_item(
        bill_id=1,
        item_id=9,
        user_id=4,
        name=None,
        quantity=None,
        unit_price=None,
        total_price=None,
        category_id=5,
        set_category=True,
    )

    assert catalog == []
    written = seen["data"]
    assert written.category_id == 5
    assert written.index_id is None


async def test_letter_case_and_spacing_do_not_open_the_catalog() -> None:
    correction = ReceiptCorrection(_Session())  # type: ignore[arg-type]
    catalog: list[object] = []

    async def owned_item(
        _bill_id: int, _item_id: int, _user_id: int
    ) -> SimpleNamespace:
        return SimpleNamespace(
            bill_id=1,
            category_id=None,
            original_text="NAPÓJ MIGDAŁOWY 1L C",
            index=SimpleNamespace(name="napój migdałowy 1l c"),
        )

    async def create_or_get_existing(
        *_args: object, **_kwargs: object
    ) -> SimpleNamespace:
        catalog.append("index")
        return SimpleNamespace(id=7)

    async def update(*_args: object, **_kwargs: object) -> str:
        return "saved"

    correction._owned_item = owned_item  # type: ignore[method-assign]
    correction.indexes.create_or_get_existing = create_or_get_existing  # type: ignore[method-assign]
    correction.items.update = update  # type: ignore[method-assign]

    await correction.save_item(
        bill_id=1,
        item_id=9,
        user_id=4,
        name="  NAPÓJ   MIGDAŁOWY 1L C ",
        quantity=None,
        unit_price=None,
        total_price=None,
    )

    assert catalog == []
