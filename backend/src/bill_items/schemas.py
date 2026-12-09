from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, field_validator

from src.bill_items.models import VerificationSource
from src.common.schemas import AppBaseModel, PaginatedResponse, json_decimal


class BillItemValidationMixin:
    @field_validator("quantity", check_fields=False)
    @classmethod
    def validate_quantity(cls, v: Decimal | None) -> Decimal | None:
        if v is not None:
            if v <= 0:
                raise ValueError("Quantity must be positive")
        return v

    @field_validator("confidence_score", check_fields=False)
    @classmethod
    def validate_confidence_score(cls, v: Decimal | None) -> Decimal | None:
        if v is not None:
            if v < 0 or v > 1:
                raise ValueError("Confidence score must be between 0.00 and 1.00")
        return v

    @field_validator("bill_id", check_fields=False)
    @classmethod
    def validate_bill_id(cls, v: int | None) -> int | None:
        if v is not None:
            if v <= 0:
                raise ValueError("Bill ID must be a positive integer")
        return v

    @field_validator("index_id", check_fields=False)
    @classmethod
    def validate_index_id(cls, v: int | None) -> int | None:
        if v is not None:
            if v <= 0:
                raise ValueError("Index ID must be a positive integer")
        return v

    @field_validator("candidate_id", check_fields=False)
    @classmethod
    def validate_candidate_id(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("Candidate ID must be a positive integer")
        return v

    @field_validator("original_text", check_fields=False)
    @classmethod
    def validate_original_text(cls, v: str | None) -> str | None:
        return v or None


# --- BASE MODEL ---
class BillItemBase(AppBaseModel, BillItemValidationMixin):
    quantity: Decimal = Field(
        ...,
        gt=0,
        description="Quantity of the item (required, must be positive, max 10 digits with 4 decimal places)",
    )

    unit_price: Decimal = Field(
        ...,
        description="Regular unit price before discount (required, non-negative, max 12 digits with 2 decimal places)",
    )

    discount_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        description="Item-level discount deducted from quantity * unit_price (non-negative, default: 0.00)",
    )

    total_price: Decimal = Field(
        ...,
        description="Paid total price of the item after discount (required, non-negative, max 12 digits with 2 decimal places)",
    )

    is_verified: bool = Field(
        False, description="Manual verification status (default: false)"
    )

    verification_source: VerificationSource = Field(
        VerificationSource.AUTO, description="Source of verification (default: auto)"
    )

    bill_id: int = Field(..., gt=0, description="Bill ID (required, must be positive)")

    index_id: int | None = Field(
        None, gt=0, description="Product index ID (optional, must be positive)"
    )

    candidate_id: int | None = Field(
        None, gt=0, description="Pending product candidate (optional, must be positive)"
    )

    original_text: str | None = Field(
        None, description="Original OCR text of the item (optional)"
    )

    confidence_score: Decimal | None = Field(
        None,
        ge=0,
        le=1,
        description="OCR confidence score (optional, range 0.00-1.00, max 3 digits with 2 decimal places)",
    )

    category_id: int | None = Field(
        None, gt=0, description="Category ID (optional, must be positive)"
    )


class BillItemCreate(BillItemBase):
    pass


class UserItemWrite(AppBaseModel):
    """Fields a person can change. Name is the only one that touches the catalog."""

    name: str | None = Field(None, min_length=1, max_length=255)
    quantity: Annotated[Decimal, BeforeValidator(json_decimal)] | None = Field(
        None, gt=0
    )
    unit_price: Annotated[Decimal, BeforeValidator(json_decimal)] | None = Field(
        None, ge=0
    )
    discount_amount: Annotated[Decimal, BeforeValidator(json_decimal)] | None = Field(
        None, ge=0
    )
    total_price: Annotated[Decimal, BeforeValidator(json_decimal)] | None = Field(
        None, ge=0
    )
    category_id: int | None = Field(None, gt=0)


class UserItemCreate(AppBaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    quantity: Annotated[Decimal, BeforeValidator(json_decimal)] = Field(..., gt=0)
    unit_price: Annotated[Decimal, BeforeValidator(json_decimal)] = Field(..., ge=0)
    discount_amount: Annotated[Decimal, BeforeValidator(json_decimal)] = Field(
        default=Decimal("0.00"), ge=0
    )
    total_price: Annotated[Decimal, BeforeValidator(json_decimal)] = Field(..., ge=0)
    category_id: int | None = Field(None, gt=0)


class BillItemUpdate(AppBaseModel, BillItemValidationMixin):
    quantity: Decimal | None = Field(None, gt=0, description="Quantity of the item")

    unit_price: Decimal | None = Field(None, ge=0, description="Unit price of the item")

    discount_amount: Decimal | None = Field(
        None, ge=0, description="Item-level discount amount"
    )

    total_price: Decimal | None = Field(
        None, ge=0, description="Total price of the item"
    )

    is_verified: bool | None = Field(None, description="Manual verification status")

    verification_source: VerificationSource | None = Field(
        None, description="Source of verification"
    )

    bill_id: int | None = Field(None, gt=0, description="Bill ID")

    index_id: int | None = Field(None, gt=0, description="Product index ID")

    candidate_id: int | None = Field(
        None, gt=0, description="Pending product candidate"
    )

    original_text: str | None = Field(None, description="Original OCR text of the item")

    category_id: int | None = Field(None, gt=0, description="Category ID")

    confidence_score: Decimal | None = Field(
        None, ge=0, le=1, description="OCR confidence score"
    )


# --- RESPONSES ---
class BillItemResponse(BillItemBase):
    id: int = Field(..., gt=0)
    created_at: datetime
    index_name: str | None = Field(
        None,
        description="Name of the product index associated with this bill item (loaded from index relationship)",
    )
    candidate_name: str | None = Field(
        None,
        description="Name of the pending candidate when the product is not in the catalog yet",
    )
    category_name: str | None = Field(
        None,
        description="Name of the category associated with this bill item (loaded from category relationship)",
    )


class BillItemListResponse(PaginatedResponse[BillItemResponse]):
    pass
