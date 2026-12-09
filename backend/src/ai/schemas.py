from decimal import Decimal

from pydantic import Field

from src.common.schemas import AppBaseModel


class NormalizedItem(AppBaseModel):
    """
    Normalized item after AI/Categorization process.
    Ready to be mapped to BillItem.
    """

    original_text: str = Field(..., description="Original OCR text")
    normalized_name: str | None = Field(None, description="Normalized product name")

    quantity: Decimal = Field(default=Decimal("1.0"), description="Quantity")
    unit_price: Decimal = Field(..., description="Regular unit price before discount")
    discount_amount: Decimal = Field(
        default=Decimal("0.00"), ge=0, description="Item-level discount amount"
    )
    total_price: Decimal = Field(..., description="Paid total price after discount")

    category_id: int | None = Field(None, description="Category ID")
    product_index_id: int | None = Field(None, description="Product Index ID")

    confidence_score: float = Field(default=1.0, description="Confidence score")

    is_confident: bool = Field(
        default=True, description="Is system confident about the result"
    )
