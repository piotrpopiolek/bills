"""Bill status follows its lines. Every line accepted and the sums equal means completed."""

import logging
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.bill_items.models import BillItem
from src.bills.models import Bill, ProcessingStatus

logger = logging.getLogger(__name__)

_MONEY = Decimal("0.01")
_SETTLED = frozenset({ProcessingStatus.TO_VERIFY, ProcessingStatus.COMPLETED})


def receipt_is_accepted(
    *,
    item_count: int,
    unverified_count: int,
    items_sum: Decimal,
    total_amount: Decimal | None,
) -> bool:
    """True when the receipt has lines, each line is accepted, and the sums match."""
    if item_count < 1 or unverified_count > 0 or total_amount is None:
        return False
    return _money(items_sum) == _money(total_amount)


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY)


def _as_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value


async def sync_bill_acceptance(session: AsyncSession, bill_id: int) -> None:
    """Close a settled receipt, or send it back to verification when the sums diverge."""
    bill = await session.get(Bill, bill_id)
    if bill is None or bill.status not in _SETTLED:
        return
    item_count = _as_int(
        await session.scalar(
            select(func.count(BillItem.id)).where(BillItem.bill_id == bill_id)
        )
    )
    unverified_count = _as_int(
        await session.scalar(
            select(func.count(BillItem.id)).where(
                BillItem.bill_id == bill_id,
                BillItem.is_verified.is_(False),
            )
        )
    )
    raw_sum = await session.scalar(
        select(func.coalesce(func.sum(BillItem.total_price), 0)).where(
            BillItem.bill_id == bill_id
        )
    )
    items_sum = raw_sum if isinstance(raw_sum, Decimal) else Decimal(0)
    accepted = receipt_is_accepted(
        item_count=item_count,
        unverified_count=unverified_count,
        items_sum=items_sum,
        total_amount=bill.total_amount,
    )
    if accepted and bill.status != ProcessingStatus.COMPLETED:
        bill.status = ProcessingStatus.COMPLETED
        logger.info(
            "Rachunek %s zamknięty: pozycje zaakceptowane, suma %s zgadza się z kwotą",
            bill_id,
            items_sum,
        )
        return
    if not accepted and bill.status == ProcessingStatus.COMPLETED:
        bill.status = ProcessingStatus.TO_VERIFY
        logger.info(
            "Rachunek %s wrócił do weryfikacji: suma pozycji %s, kwota rachunku %s",
            bill_id,
            items_sum,
            bill.total_amount,
        )
