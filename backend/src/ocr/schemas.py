import logging
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from src.common.schemas import AppBaseModel

logger = logging.getLogger(__name__)

_MONEY = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY, rounding=ROUND_HALF_UP)


class OCRItem(AppBaseModel):
    """Pojedyncza uzgodniona pozycja z paragonu (Intermediate Representation)"""

    name: str = Field(..., max_length=500, description="Nazwa produktu z paragonu")
    quantity: Decimal = Field(default=Decimal("1.0"), description="Ilość")
    unit_price: Decimal | None = Field(
        None, description="Cena jednostkowa przed rabatem"
    )
    discount_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        description="Łączna kwota rabatu/opustu przypisana do tej pozycji",
    )
    total_price: Decimal = Field(
        ..., description="Kwota zapłacona za pozycję (po rabacie)"
    )
    category_suggestion: str | None = Field(
        None, max_length=100, description="Sugerowana kategoria produktu (z LLM)"
    )
    confidence_score: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Ocena pewności odczytu (0.0-1.0)"
    )


class OCRReceiptData(AppBaseModel):
    """Dane paragonu wyekstrahowane przez LLM i uzgodnione deterministycznie"""

    shop_name: str | None = Field(None, max_length=200, description="Nazwa sklepu")
    shop_address: str | None = Field(None, max_length=500, description="Adres sklepu")
    date: datetime | None = Field(None, description="Data i czas zakupu")
    total_amount: Decimal = Field(..., description="Łączna kwota paragonu (SUMA PLN)")
    printed_discounts_total: Decimal | None = Field(
        None,
        ge=0,
        description="Wydrukowane podsumowanie opustów (pole kontrolne, nieodejmowane drugi raz)",
    )
    unallocated_discount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        description="Rabaty z taśmy nieprzypisane do żadnej pozycji",
    )
    items: list[OCRItem] = Field(default_factory=list, description="Lista pozycji")
    currency: str = Field(default="PLN", max_length=3, description="Waluta")
    requires_verification: bool = Field(
        default=False, description="Flaga wymaga weryfikacji"
    )

    @model_validator(mode="after")
    def validate_total_amount(self) -> OCRReceiptData:
        """
        Dwupoziomowa walidacja sumy pozycji po rabatach vs total_amount.

        Tolerancje:
        - > 20% różnicy: rzuca błąd (prawdopodobnie poważny błąd OCR - ERROR status)
        - >= 0.01 PLN różnicy lub nieprzypisany rabat: ustawia requires_verification (TO_VERIFY)

        Zgodne z regułą domykania rachunku (acceptance.py), która wymaga równości
        sumy pozycji z kwotą paragonu co do grosza.
        """
        if not self.items:
            return self

        items_sum = sum((item.total_price for item in self.items), Decimal("0.00"))
        difference = abs(_money(items_sum) - _money(self.total_amount))

        if self.total_amount == 0:
            if difference > 0:
                raise ValueError("Total amount is 0, but items sum is not zero")
            if self.unallocated_discount > 0:
                object.__setattr__(self, "requires_verification", True)
            return self

        percentage_diff = (difference / self.total_amount) * Decimal("100")

        if percentage_diff > Decimal("20.0"):
            raise ValueError(
                f"Krytyczna rozbieżność w sumie! "
                f"Suma pozycji: {items_sum} PLN, "
                f"Total amount: {self.total_amount} PLN, "
                f"Różnica: {difference} PLN ({percentage_diff:.1f}%). "
                f"Prawdopodobnie poważny błąd OCR - paragon zostanie odrzucony."
            )

        if difference >= _MONEY or self.unallocated_discount > 0:
            object.__setattr__(self, "requires_verification", True)
            logger.warning(
                "Total amount mismatch or unallocated discount detected (requires verification). "
                "Items sum: %s PLN, Total amount: %s PLN, Difference: %s PLN (%.1f%%), "
                "Unallocated discount: %s PLN",
                items_sum,
                self.total_amount,
                difference,
                percentage_diff,
                self.unallocated_discount,
            )

        return self


class OCRExtractResponse(AppBaseModel):
    """Odpowiedź endpointu OCR"""

    success: bool = Field(default=True, description="Status operacji")
    message: str = Field(
        default="Ekstrakcja zakończona pomyślnie",
        description="Komunikat dla użytkownika",
    )
    data: OCRReceiptData = Field(..., description="Wyekstrahowane dane")
    raw_text: str | None = Field(
        None, description="Surowy tekst z OCR (opcjonalnie, do debugowania)"
    )
    execution_time: float = Field(..., description="Czas przetwarzania w sekundach")


# Strict Mode Schema dla LLM
class LLMReceiptItem(AppBaseModel):
    """Strict schema dla pojedynczej linii z taśmy paragonu (sprzedaż albo opust/rabat)."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    line_type: Literal["item", "discount"] = "item"
    name: str
    quantity: float = 1.0
    unit_price: float | None = None
    total_price: float
    category_suggestion: str | None = None
    confidence_score: float = 1.0


class LLMReceiptExtraction(AppBaseModel):
    """Strict schema dla całego paragonu - używane w komunikacji z LLM"""

    model_config = ConfigDict(strict=True, extra="forbid")

    shop_name: str | None = None
    shop_address: str | None = None
    date: str | None = (
        None  # Date in ISO 8601 (preferred) or formats like DD/MM/YYYY HH:MM, DD.MM.YYYY HH:MM
    )
    total_amount: float
    printed_discounts_total: float | None = None
    items: list[LLMReceiptItem]
    currency: str = "PLN"
