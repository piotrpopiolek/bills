"""Unit tests for deterministic receipt line & discount reconciliation."""

from decimal import Decimal

import pytest

from src.ocr.reconciliation import is_summary_discount_label, reconcile_extracted_lines
from src.ocr.schemas import LLMReceiptExtraction, LLMReceiptItem, OCRReceiptData
from src.ocr.services import OCRService


def test_dino_bill_139_attaches_butter_discount_and_matches_total() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="MASLO EKSTRA 200G C",
            quantity=2.0,
            unit_price=5.99,
            total_price=11.98,
            category_suggestion="Nabiał",
            confidence_score=0.95,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST MASLO EKSTRA 200G C",
            quantity=1.0,
            unit_price=None,
            total_price=-3.00,
            category_suggestion=None,
            confidence_score=0.95,
        ),
        LLMReceiptItem(
            line_type="item",
            name="POZOSTALE ZAKUPY",
            quantity=1.0,
            unit_price=77.56,
            total_price=77.56,
            category_suggestion="Inne",
            confidence_score=0.95,
        ),
    ]

    result = reconcile_extracted_lines(
        raw_lines,
        total_amount=Decimal("86.54"),
        printed_discounts_total=Decimal("3.00"),
    )

    assert len(result.items) == 2
    butter = result.items[0]
    assert butter.name == "MASLO EKSTRA 200G C"
    assert butter.quantity == Decimal("2.0")
    assert butter.unit_price == Decimal("5.99")
    assert butter.discount_amount == Decimal("3.00")
    assert butter.total_price == Decimal("8.98")
    assert result.printed_discounts_total == Decimal("3.00")
    assert result.unallocated_discount == Decimal("0.00")

    receipt = OCRReceiptData(
        shop_name="Dino Polska S.A.",
        total_amount=Decimal("86.54"),
        printed_discounts_total=result.printed_discounts_total,
        unallocated_discount=result.unallocated_discount,
        items=result.items,
    )
    assert receipt.requires_verification is False
    assert sum((i.total_price for i in receipt.items), Decimal("0.00")) == Decimal(
        "86.54"
    )


def test_footer_summary_in_items_is_not_double_subtracted() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="MASLO EKSTRA 200G C",
            quantity=2.0,
            unit_price=5.99,
            total_price=11.98,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST MASLO EKSTRA 200G C",
            total_price=-3.00,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUSTY ŁĄCZNIE",
            total_price=-3.00,
        ),
    ]

    result = reconcile_extracted_lines(raw_lines, total_amount=Decimal("8.98"))

    assert len(result.items) == 1
    assert result.items[0].discount_amount == Decimal("3.00")
    assert result.items[0].total_price == Decimal("8.98")
    assert result.printed_discounts_total == Decimal("3.00")
    assert result.unallocated_discount == Decimal("0.00")


def test_net_priced_receipt_prevents_double_deduction() -> None:
    """Drogasil / net-printed shape: lines already sum to SUMA PLN."""
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="LEK A",
            quantity=1.0,
            unit_price=118.86,
            total_price=118.86,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST LEK A",
            total_price=-27.60,
        ),
    ]

    result = reconcile_extracted_lines(
        raw_lines,
        total_amount=Decimal("118.86"),
        printed_discounts_total=Decimal("27.60"),
    )

    assert len(result.items) == 1
    assert result.items[0].discount_amount == Decimal("0.00")
    assert result.items[0].total_price == Decimal("118.86")
    assert result.unallocated_discount == Decimal("0.00")


def test_multiple_item_discounts_match_with_polish_diacritics_and_truncation() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="NALEŚNIKI Z SEREM C",
            quantity=1.0,
            unit_price=9.50,
            total_price=9.50,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST NALESNIKI Z SEREM",
            total_price=-1.84,
        ),
        LLMReceiptItem(
            line_type="item",
            name="BAGIETKA CHICKEN BIT NA C",
            quantity=2.0,
            unit_price=12.99,
            total_price=25.98,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST BAGIETKA CHICKEN BIT",
            total_price=-12.00,
        ),
    ]

    result = reconcile_extracted_lines(raw_lines, total_amount=Decimal("21.64"))

    assert len(result.items) == 2
    assert result.items[0].discount_amount == Decimal("1.84")
    assert result.items[0].total_price == Decimal("7.66")
    assert result.items[1].unit_price == Decimal("12.99")
    assert result.items[1].discount_amount == Decimal("12.00")
    assert result.items[1].total_price == Decimal("13.98")
    assert result.unallocated_discount == Decimal("0.00")


def test_generic_discount_label_attaches_to_immediately_preceding_item() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="CZEKOLADA MILKA 100G",
            quantity=2.0,
            unit_price=5.49,
            total_price=10.98,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="Rabat promocyjny",
            total_price=-3.50,
        ),
        LLMReceiptItem(
            line_type="item",
            name="MLEKO UHT 1L",
            quantity=3.0,
            unit_price=3.69,
            total_price=11.07,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="Rabat z kartą Moja Biedronka",
            total_price=-1.50,
        ),
    ]

    result = reconcile_extracted_lines(raw_lines, total_amount=Decimal("17.05"))

    assert [item.discount_amount for item in result.items] == [
        Decimal("3.50"),
        Decimal("1.50"),
    ]
    assert [item.total_price for item in result.items] == [
        Decimal("7.48"),
        Decimal("9.57"),
    ]


def test_non_divisible_multibuy_keeps_exact_shelf_price_and_paid_total() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="JOGURT NATURALNY",
            quantity=3.0,
            unit_price=4.99,
            total_price=14.97,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="OPUST JOGURT NATURALNY",
            total_price=-5.00,
        ),
    ]

    result = reconcile_extracted_lines(raw_lines, total_amount=Decimal("9.97"))

    assert result.items[0].quantity == Decimal("3.0")
    assert result.items[0].unit_price == Decimal("4.99")
    assert result.items[0].discount_amount == Decimal("5.00")
    assert result.items[0].total_price == Decimal("9.97")


def test_deep_discount_over_20_percent_does_not_fail_ocr_validation() -> None:
    """A 50% promo would fail the 20% check if discounts were omitted, but passes when reconciled."""
    extraction = LLMReceiptExtraction(
        shop_name="Dino",
        total_amount=10.00,
        printed_discounts_total=10.00,
        items=[
            LLMReceiptItem(
                line_type="item",
                name="KAWA 500G",
                quantity=2.0,
                unit_price=10.00,
                total_price=20.00,
            ),
            LLMReceiptItem(
                line_type="discount",
                name="OPUST KAWA 500G",
                total_price=-10.00,
            ),
        ],
    )
    service = OCRService(model=None)

    parsed = service._parse_response(extraction)

    assert len(parsed.items) == 1
    assert parsed.items[0].unit_price == Decimal("10.00")
    assert parsed.items[0].discount_amount == Decimal("10.00")
    assert parsed.items[0].total_price == Decimal("10.00")
    assert parsed.requires_verification is False


def test_basket_coupon_at_end_stays_unallocated_and_requires_verification() -> None:
    raw_lines = [
        LLMReceiptItem(
            line_type="item",
            name="SER GOUDA 250G",
            quantity=1.0,
            unit_price=10.00,
            total_price=10.00,
        ),
        LLMReceiptItem(
            line_type="item",
            name="MASLO EXTRA 200G",
            quantity=1.0,
            unit_price=10.00,
            total_price=10.00,
        ),
        LLMReceiptItem(
            line_type="discount",
            name="RABAT LIDL PLUS",
            total_price=-2.00,
        ),
    ]

    result = reconcile_extracted_lines(raw_lines, total_amount=Decimal("18.00"))

    assert [item.discount_amount for item in result.items] == [
        Decimal("0.00"),
        Decimal("0.00"),
    ]
    assert result.unallocated_discount == Decimal("2.00")

    receipt = OCRReceiptData(
        shop_name="Lidl",
        total_amount=Decimal("18.00"),
        unallocated_discount=result.unallocated_discount,
        items=result.items,
    )
    assert receipt.requires_verification is True


def test_small_gap_under_5_percent_still_flags_verification() -> None:
    receipt = OCRReceiptData(
        shop_name="Dino",
        total_amount=Decimal("86.54"),
        items=[
            reconcile_extracted_lines(
                [
                    LLMReceiptItem(
                        line_type="item",
                        name="ZAKUPY",
                        quantity=1.0,
                        unit_price=89.54,
                        total_price=89.54,
                    )
                ],
                total_amount=Decimal("86.54"),
            ).items[0]
        ],
    )
    assert receipt.requires_verification is True


def test_sanitize_schema_converts_optional_anyof_to_nullable_and_keeps_enum() -> None:
    service = OCRService(model=None)
    schema = LLMReceiptExtraction.model_json_schema()
    service._sanitize_schema(schema)

    assert "$defs" not in schema
    assert "printed_discounts_total" in schema["properties"]
    printed_prop = schema["properties"]["printed_discounts_total"]
    assert printed_prop["type"] == "number"
    assert printed_prop["nullable"] is True
    assert "anyOf" not in printed_prop

    item_props = schema["properties"]["items"]["items"]["properties"]
    assert item_props["line_type"]["enum"] == ["item", "discount"]
    assert item_props["unit_price"]["type"] == "number"
    assert item_props["unit_price"]["nullable"] is True


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("OPUSTY ŁĄCZNIE", True),
        ("OPUSTY LACZNIE", True),
        ("RAZEM RABAT", True),
        ("ZAOSZCZĘDZONO", True),
        ("TWÓJ RABAT OGÓŁEM", True),
        ("OPUST MASLO EKSTRA 200G C", False),
        ("Rabat promocyjny", False),
    ],
)
def test_summary_discount_label_detection(label: str, expected: bool) -> None:
    assert is_summary_discount_label(label) is expected
