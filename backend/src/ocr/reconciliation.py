"""Deterministic reconciliation of raw receipt tape lines and discounts.

The LLM only transcribes lines as printed on the receipt. This module:
1. Separates footer summary lines (e.g. "OPUSTY ŁĄCZNIE") from actual line discounts.
2. Attaches item-level discount lines to their sale item using POSNET/fiskaltrust rules
   (tape order + normalized product name matching + discount <= gross total).
3. Guards against double deduction on net-priced receipts (Bessa's rule) by comparing
   the raw and discounted sums against SUMA PLN (`total_amount`).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from src.ocr.schemas import LLMReceiptItem, OCRItem
from src.product_indexes.normalization import normalize_product_name

logger = logging.getLogger(__name__)

_MONEY = Decimal("0.01")
_ZERO = Decimal("0.00")

_POLISH_FOLD = str.maketrans(
    {
        "ą": "a",
        "ć": "c",
        "ę": "e",
        "ł": "l",
        "ń": "n",
        "ó": "o",
        "ś": "s",
        "ź": "z",
        "ż": "z",
    }
)

_VAT_CODES = frozenset({"a", "b", "c", "d", "e", "f", "g"})

# Footer summary labels that repeat discounts already listed or embedded in prices.
_SUMMARY_LABELS = (
    "opusty lacznie",
    "opust lacznie",
    "opusty razem",
    "razem opusty",
    "razem rabat",
    "rabat razem",
    "rabaty razem",
    "rabaty lacznie",
    "suma rabatow",
    "suma opustow",
    "laczny rabat",
    "laczny opust",
    "twoj rabat",
    "zaoszczedzono",
    "z oszczedzono",
    "oszczedzasz",
    "oszczednosc",
    "udzielony rabat",
    "udzielone rabaty",
    "rabat ogolem",
)

# Discount labels that represent basket/coupon reductions when placed at the end of the tape.
_BASKET_LABELS = (
    "kupon",
    "bon",
    "voucher",
    "rabat lidl plus",
    "rabat od sumy",
    "rabat na paragon",
    "rabat globalny",
    "rabat koszykowy",
    "rabat paragonowy",
    "opust od sumy",
    "opust na paragon",
)

# Generic item-level discount labels printed directly beneath a sale line without repeating its name.
_GENERIC_ITEM_LABELS = frozenset(
    {
        "opust",
        "rabat",
        "upust",
        "znizka",
        "obnizka",
        "bonifikata",
        "promocja",
        "rabat promocyjny",
        "opust promocyjny",
        "rabat z karta",
        "opust z karta",
        "rabat z karta moja biedronka",
        "rabat moja biedronka",
        "rabat klub rossmann",
        "rabat z apka",
        "rabat z aplikacja",
        "opust zappka",
        "rabat zappka",
        "rabat kaufland card",
        "rabat klub",
    }
)

# Ordered longest-first so compound prefixes are stripped before single words.
_LEADING_DISCOUNT_PREFIXES = (
    "rabat z karta moja biedronka",
    "rabat moja biedronka",
    "rabat klub rossmann",
    "rabat promocyjny",
    "opust promocyjny",
    "rabat z karta",
    "opust z karta",
    "bonifikata",
    "promocja",
    "obnizka",
    "znizka",
    "opust",
    "rabat",
    "upust",
)


@dataclass(frozen=True)
class ReconciledReceipt:
    items: list[OCRItem]
    printed_discounts_total: Decimal | None
    unallocated_discount: Decimal


@dataclass
class _SaleEntry:
    name: str
    quantity: Decimal
    unit_price: Decimal
    gross_total: Decimal
    category_suggestion: str | None
    confidence_score: float
    discount_amount: Decimal = _ZERO

    def can_accept(self, amount: Decimal) -> bool:
        return amount > _ZERO and self.discount_amount + amount <= self.gross_total


@dataclass(frozen=True)
class _RawSaleEvent:
    raw: LLMReceiptItem


@dataclass(frozen=True)
class _RawDiscountEvent:
    name: str
    amount: Decimal


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY, rounding=ROUND_HALF_UP)


def _fold(text: str | None) -> str:
    return normalize_product_name(text).translate(_POLISH_FOLD)


def _strip_vat_code(folded: str) -> str:
    tokens = folded.split()
    if len(tokens) > 1 and tokens[-1] in _VAT_CODES:
        return " ".join(tokens[:-1])
    return folded


def is_summary_discount_label(name: str) -> bool:
    """True when a line text is a receipt footer discount summary, not an item discount."""
    folded = _strip_vat_code(_fold(name))
    if not folded:
        return False
    return any(
        folded == label or folded.startswith(f"{label} ") for label in _SUMMARY_LABELS
    )


def _is_basket_discount(name: str) -> bool:
    folded = _strip_vat_code(_fold(name))
    if not folded:
        return False
    return any(
        folded == label or folded.startswith(f"{label} ") for label in _BASKET_LABELS
    )


def _is_generic_item_discount(name: str) -> bool:
    folded = _strip_vat_code(_fold(name))
    return not folded or folded in _GENERIC_ITEM_LABELS


def _extract_discount_target(name: str) -> str:
    """Strip leading discount keywords and trailing VAT code to recover the item name."""
    folded = _strip_vat_code(_fold(name))
    if not folded or folded in _GENERIC_ITEM_LABELS:
        return ""
    for prefix in _LEADING_DISCOUNT_PREFIXES:
        if folded == prefix:
            return ""
        if folded.startswith(f"{prefix} "):
            remainder = folded[len(prefix) :].strip()
            return _strip_vat_code(remainder)
    return folded


def _names_match(target: str, item_name: str) -> bool:
    """True when a discount line's product reference matches a sale item's name."""
    if not target:
        return False
    item_key = _strip_vat_code(_fold(item_name))
    if not item_key:
        return False
    if target == item_key:
        return True
    if len(target) >= 4 and (
        item_key.startswith(target) or target.startswith(item_key)
    ):
        return True
    target_tokens = set(target.split())
    item_tokens = set(item_key.split())
    if not target_tokens or not target_tokens.issubset(item_tokens):
        return False
    return len(target_tokens) >= 2 or len(target) >= 4


def _build_sale_entry(raw: LLMReceiptItem) -> _SaleEntry:
    raw_qty = Decimal(str(raw.quantity))
    quantity = raw_qty if raw_qty > 0 else Decimal("1")
    gross_total = _money(Decimal(str(raw.total_price)))
    raw_unit = Decimal(str(raw.unit_price)) if raw.unit_price is not None else None
    if raw_unit is not None and (
        raw_unit > _ZERO or (raw_unit == _ZERO and gross_total == _ZERO)
    ):
        unit_price = _money(raw_unit)
    else:
        unit_price = _money(gross_total / quantity)
    return _SaleEntry(
        name=raw.name,
        quantity=quantity,
        unit_price=unit_price,
        gross_total=gross_total,
        category_suggestion=raw.category_suggestion,
        confidence_score=raw.confidence_score,
    )


def _attach_discount(
    *,
    discount: _RawDiscountEvent,
    sale_entries: list[_SaleEntry],
    has_following_sale: bool,
) -> bool:
    """Attach one discount event to a matching sale line. Returns True if attached."""
    if not sale_entries:
        return False

    prev_sale = sale_entries[-1]

    if _is_basket_discount(discount.name):
        if (
            has_following_sale
            and prev_sale.discount_amount == _ZERO
            and prev_sale.can_accept(discount.amount)
        ):
            prev_sale.discount_amount += discount.amount
            return True
        return False

    if _is_generic_item_discount(discount.name):
        if prev_sale.discount_amount == _ZERO and prev_sale.can_accept(discount.amount):
            prev_sale.discount_amount += discount.amount
            return True
        return False

    target = _extract_discount_target(discount.name)
    if _names_match(target, prev_sale.name) and prev_sale.can_accept(discount.amount):
        prev_sale.discount_amount += discount.amount
        return True

    earlier_matches = [
        entry
        for entry in sale_entries[:-1]
        if _names_match(target, entry.name) and entry.can_accept(discount.amount)
    ]
    if len(earlier_matches) == 1:
        earlier_matches[0].discount_amount += discount.amount
        return True

    unclaimed_matches = [
        entry for entry in earlier_matches if entry.discount_amount == _ZERO
    ]
    if len(unclaimed_matches) == 1:
        unclaimed_matches[0].discount_amount += discount.amount
        return True

    return False


def reconcile_extracted_lines(
    raw_lines: Sequence[LLMReceiptItem],
    *,
    total_amount: Decimal,
    printed_discounts_total: Decimal | None = None,
) -> ReconciledReceipt:
    """Reconcile raw LLM receipt lines into product items with attached discounts."""
    normalized_total = _money(total_amount)
    normalized_printed = (
        _money(abs(printed_discounts_total))
        if printed_discounts_total is not None
        else None
    )

    events: list[_RawSaleEvent | _RawDiscountEvent] = []
    for raw in raw_lines:
        raw_total = Decimal(str(raw.total_price))
        is_discount = raw.line_type == "discount" or raw_total < _ZERO
        if not is_discount:
            events.append(_RawSaleEvent(raw=raw))
            continue

        amount = _money(abs(raw_total))
        if amount <= _ZERO:
            continue

        if is_summary_discount_label(raw.name):
            if normalized_printed is None:
                normalized_printed = amount
            continue

        events.append(_RawDiscountEvent(name=raw.name, amount=amount))

    sale_entries: list[_SaleEntry] = []
    unallocated_discounts: list[Decimal] = []

    for idx, event in enumerate(events):
        if isinstance(event, _RawSaleEvent):
            sale_entries.append(_build_sale_entry(event.raw))
            continue

        has_following_sale = any(
            isinstance(later, _RawSaleEvent) for later in events[idx + 1 :]
        )
        attached = _attach_discount(
            discount=event,
            sale_entries=sale_entries,
            has_following_sale=has_following_sale,
        )
        if not attached:
            unallocated_discounts.append(event.amount)

    raw_sum = sum((entry.gross_total for entry in sale_entries), _ZERO)
    attached_sum = sum((entry.discount_amount for entry in sale_entries), _ZERO)
    unallocated_sum = sum(unallocated_discounts, _ZERO)

    raw_gap = abs(raw_sum - normalized_total)
    after_attached_gap = abs((raw_sum - attached_sum) - normalized_total)

    # Guard against double deduction on net-priced receipts (Bessa's rule):
    # if the raw sale lines already match SUMA PLN, printed discounts are informational.
    if (
        (attached_sum > _ZERO or unallocated_sum > _ZERO)
        and raw_gap <= _MONEY
        and after_attached_gap > raw_gap
    ):
        logger.info(
            "Net-priced receipt detected: raw lines sum %s matches total %s; "
            "keeping %s PLN in printed discounts as informational control only.",
            raw_sum,
            normalized_total,
            attached_sum + unallocated_sum,
        )
        for entry in sale_entries:
            entry.discount_amount = _ZERO
        unallocated_sum = _ZERO
    elif unallocated_sum > _ZERO and after_attached_gap <= _MONEY:
        # Attached item discounts already reconcile SUMA PLN; any leftover discount line
        # was a repeated footer summary line under an unrecognized label.
        logger.info(
            "Attached item discounts (%s PLN) already match total %s PLN; "
            "ignoring duplicate summary discount %s PLN.",
            attached_sum,
            normalized_total,
            unallocated_sum,
        )
        if normalized_printed is None:
            normalized_printed = unallocated_sum
        unallocated_sum = _ZERO

    if normalized_printed is not None and attached_sum > _ZERO:
        if normalized_printed != attached_sum + unallocated_sum:
            logger.info(
                "Printed discount summary (%s PLN) differs from line discounts (%s PLN); "
                "using reconciled line discounts against total_amount (%s PLN).",
                normalized_printed,
                attached_sum + unallocated_sum,
                normalized_total,
            )

    reconciled_items = [
        OCRItem(
            name=entry.name,
            quantity=entry.quantity,
            unit_price=entry.unit_price,
            discount_amount=entry.discount_amount,
            total_price=_money(entry.gross_total - entry.discount_amount),
            category_suggestion=entry.category_suggestion,
            confidence_score=entry.confidence_score,
        )
        for entry in sale_entries
    ]

    return ReconciledReceipt(
        items=reconciled_items,
        printed_discounts_total=normalized_printed,
        unallocated_discount=unallocated_sum,
    )
