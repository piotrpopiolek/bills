from types import SimpleNamespace

from src.bill_items.schemas import BillItemUpdate
from src.bills.verification_service import BillVerificationService


async def test_skip_marks_the_line_verified_without_the_catalog() -> None:
    seen: dict[str, BillItemUpdate] = {}

    class _Items:
        async def get_by_id(self, _item_id: int) -> SimpleNamespace:
            return SimpleNamespace(bill_id=3)

        async def update(
            self,
            _item_id: int,
            data: BillItemUpdate,
            user_id: int | None = None,
        ) -> str:
            del user_id
            seen["data"] = data
            return "skipped"

    service = BillVerificationService(
        session=None,  # type: ignore[arg-type]
        bill_service=None,  # type: ignore[arg-type]
        bill_item_service=_Items(),  # type: ignore[arg-type]
        product_learning_service=None,  # type: ignore[arg-type]
    )

    async def allow(_bill_id: int, _user_id: int) -> None:
        return None

    service._verify_bill_ownership = allow  # type: ignore[method-assign]
    result = await service.skip_item(9, 4)
    assert result == "skipped"
    assert seen["data"].is_verified is True
    assert "verification_source" not in seen["data"].model_fields_set
