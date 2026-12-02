"""A receipt closes only when every line is accepted and the sums match."""

from decimal import Decimal
from types import SimpleNamespace

from src.bills.acceptance import receipt_is_accepted, sync_bill_acceptance
from src.bills.models import ProcessingStatus


def test_matching_accepted_lines_close_the_receipt() -> None:
    assert (
        receipt_is_accepted(
            item_count=2,
            unverified_count=0,
            items_sum=Decimal("86.54"),
            total_amount=Decimal("86.54"),
        )
        is True
    )


def test_a_grosz_gap_keeps_the_receipt_open() -> None:
    assert (
        receipt_is_accepted(
            item_count=2,
            unverified_count=0,
            items_sum=Decimal("89.54"),
            total_amount=Decimal("86.54"),
        )
        is False
    )


def test_an_open_line_keeps_the_receipt_open() -> None:
    assert (
        receipt_is_accepted(
            item_count=2,
            unverified_count=1,
            items_sum=Decimal("10.00"),
            total_amount=Decimal("10.00"),
        )
        is False
    )


def test_a_receipt_without_lines_stays_open() -> None:
    assert (
        receipt_is_accepted(
            item_count=0,
            unverified_count=0,
            items_sum=Decimal("0"),
            total_amount=Decimal("0"),
        )
        is False
    )


def test_a_receipt_without_a_total_stays_open() -> None:
    assert (
        receipt_is_accepted(
            item_count=1,
            unverified_count=0,
            items_sum=Decimal("10.00"),
            total_amount=None,
        )
        is False
    )


class _Session:
    def __init__(
        self,
        bill: SimpleNamespace | None,
        *,
        item_count: int = 1,
        unverified_count: int = 0,
        items_sum: Decimal = Decimal("10.00"),
    ) -> None:
        self.bill = bill
        self._values = [item_count, unverified_count, items_sum]
        self.scalar_calls = 0

    async def get(self, _model: object, _key: int) -> SimpleNamespace | None:
        return self.bill

    async def scalar(self, _stmt: object) -> int | Decimal:
        value = self._values[self.scalar_calls]
        self.scalar_calls += 1
        return value


async def test_sync_closes_a_receipt_waiting_for_verification() -> None:
    bill = SimpleNamespace(
        status=ProcessingStatus.TO_VERIFY, total_amount=Decimal("10.00")
    )
    await sync_bill_acceptance(_Session(bill), 9)  # type: ignore[arg-type]
    assert bill.status == ProcessingStatus.COMPLETED


async def test_sync_keeps_a_closed_receipt_when_the_sum_still_matches() -> None:
    bill = SimpleNamespace(
        status=ProcessingStatus.COMPLETED, total_amount=Decimal("10.00")
    )
    await sync_bill_acceptance(_Session(bill), 9)  # type: ignore[arg-type]
    assert bill.status == ProcessingStatus.COMPLETED


async def test_sync_reopens_a_closed_receipt_when_the_sum_breaks() -> None:
    bill = SimpleNamespace(
        status=ProcessingStatus.COMPLETED, total_amount=Decimal("10.00")
    )
    await sync_bill_acceptance(
        _Session(bill, items_sum=Decimal("12.00")),  # type: ignore[arg-type]
        9,
    )
    assert bill.status == ProcessingStatus.TO_VERIFY


async def test_sync_leaves_a_pending_receipt_alone() -> None:
    bill = SimpleNamespace(
        status=ProcessingStatus.PENDING, total_amount=Decimal("10.00")
    )
    session = _Session(bill)
    await sync_bill_acceptance(session, 9)  # type: ignore[arg-type]
    assert bill.status == ProcessingStatus.PENDING
    assert session.scalar_calls == 0


async def test_sync_ignores_a_missing_receipt() -> None:
    session = _Session(None)
    await sync_bill_acceptance(session, 9)  # type: ignore[arg-type]
    assert session.scalar_calls == 0
