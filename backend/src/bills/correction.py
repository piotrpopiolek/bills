"""User edits on a receipt. A new name grows as a candidate; the catalog waits for three."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.ai.usage import ModelUsage
from src.bill_items.models import BillItem, VerificationSource
from src.bill_items.schemas import BillItemCreate, BillItemResponse, BillItemUpdate
from src.bill_items.services import BillItemService
from src.bills.models import Bill
from src.common.exceptions import BillAccessDeniedError, ResourceNotFoundError
from src.config import settings
from src.product_candidates.models import ProductCandidate
from src.product_index_aliases.services import ProductIndexAliasService
from src.product_indexes.models import ProductIndex
from src.product_indexes.normalization import normalize_product_name
from src.product_indexes.schemas import ProductIndexCreate
from src.product_indexes.services import ProductIndexService


def names_differ(left: str | None, right: str | None) -> bool:
    return normalize_product_name(left) != normalize_product_name(right)


def alias_for_rename(
    original_text: str | None, previous_name: str, new_name: str
) -> str | None:
    """The receipt wording that should point at the name the user chose."""
    if not names_differ(previous_name, new_name):
        return None
    raw = (original_text or previous_name).strip()
    if not raw or not names_differ(raw, new_name):
        return None
    return raw


def displayed_name(item: BillItem) -> str:
    if item.index is not None and item.index.name:
        return item.index.name
    candidate = getattr(item, "candidate", None)
    if candidate is not None and candidate.representative_name:
        return str(candidate.representative_name)
    return item.original_text or ""


class ReceiptCorrection:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.items = BillItemService(session)
        self.indexes = ProductIndexService(session, usage=ModelUsage(session))
        self.aliases = ProductIndexAliasService(session)

    async def save_item(
        self,
        *,
        bill_id: int,
        item_id: int,
        user_id: int,
        name: str | None,
        quantity: Decimal | None,
        unit_price: Decimal | None,
        total_price: Decimal | None,
    ) -> BillItemResponse:
        item = await self._owned_item(bill_id, item_id, user_id)
        update = BillItemUpdate(
            is_verified=True,
            verification_source=VerificationSource.USER,
        )
        if quantity is not None:
            update = update.model_copy(update={"quantity": quantity})
        if unit_price is not None:
            update = update.model_copy(update={"unit_price": unit_price})
        if total_price is not None:
            update = update.model_copy(update={"total_price": total_price})
        try:
            if name is not None and names_differ(displayed_name(item), name):
                index_id, candidate_id = await self._place_name(item, user_id, name)
                update = update.model_copy(
                    update={"index_id": index_id, "candidate_id": candidate_id}
                )
            saved = await self.items.update(item_id, update, user_id, commit=False)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return saved

    async def add_item(
        self,
        *,
        bill_id: int,
        user_id: int,
        name: str,
        quantity: Decimal,
        unit_price: Decimal,
        total_price: Decimal,
    ) -> BillItemResponse:
        await self._owned_bill(bill_id, user_id)
        cleaned = name.strip()
        try:
            holder = BillItem(
                bill_id=bill_id,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                original_text=cleaned,
                is_verified=True,
                verification_source=VerificationSource.USER,
            )
            index_id, candidate_id = await self._place_name(holder, user_id, cleaned)
            created = await self.items.create(
                BillItemCreate(
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price,
                    is_verified=True,
                    verification_source=VerificationSource.USER,
                    bill_id=bill_id,
                    index_id=index_id,
                    candidate_id=candidate_id,
                    original_text=cleaned,
                ),
                commit=False,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return created

    async def delete_item(self, *, bill_id: int, item_id: int, user_id: int) -> None:
        item = await self._owned_item(bill_id, item_id, user_id)
        await self.session.delete(item)
        await self.session.commit()

    async def _place_name(
        self, item: BillItem, user_id: int, name: str
    ) -> tuple[int | None, int | None]:
        """Return the catalog id or the pending candidate id. Embedding waits for the product."""
        normalized = normalize_product_name(name)
        if not normalized:
            raise ValueError("Product name cannot be empty")
        product = await self._catalog_product(normalized)
        if product is not None:
            await self._alias_ocr(item, user_id, product.id, product.name)
            return product.id, None
        candidate = await self._grow_candidate(normalized, item.category_id)
        if candidate.user_confirmations >= settings.PRODUCT_INDEX_ACCEPTANCE_THRESHOLD:
            promoted = await self._promote(candidate, item, user_id)
            return promoted.id, None
        return None, candidate.id

    async def _catalog_product(self, normalized: str) -> ProductIndex | None:
        row = await self.session.scalar(
            select(ProductIndex).where(func.lower(ProductIndex.name) == normalized)
        )
        if not isinstance(row, ProductIndex):
            return None
        return row

    async def _grow_candidate(
        self, normalized: str, category_id: int | None
    ) -> ProductCandidate:
        row = await self.session.scalar(
            select(ProductCandidate).where(
                ProductCandidate.representative_name == normalized,
                ProductCandidate.status == "pending",
            )
        )
        candidate = row if isinstance(row, ProductCandidate) else None
        if candidate is None:
            candidate = ProductCandidate(
                representative_name=normalized,
                user_confirmations=1,
                category_id=category_id,
                status="pending",
            )
            self.session.add(candidate)
        else:
            candidate.user_confirmations += 1
            if candidate.category_id is None and category_id is not None:
                candidate.category_id = category_id
        await self.session.flush()
        return candidate

    async def _promote(
        self, candidate: ProductCandidate, current: BillItem, user_id: int
    ) -> ProductIndex:
        product = await self.indexes.create_or_get_existing(
            ProductIndexCreate(
                name=candidate.representative_name,
                category_id=candidate.category_id,
            ),
            commit=False,
        )
        candidate.status = "approved"
        candidate.product_index_id = product.id
        linked = list(
            await self.session.scalars(
                select(BillItem).where(BillItem.candidate_id == candidate.id)
            )
        )
        for row in linked:
            row.index_id = product.id
            row.candidate_id = None
            await self._alias_ocr(row, user_id, product.id, product.name)
        await self._alias_ocr(current, user_id, product.id, product.name)
        return product

    async def _alias_ocr(
        self, item: BillItem, user_id: int, index_id: int, product_name: str
    ) -> None:
        raw = (item.original_text or "").strip()
        if not raw or not names_differ(raw, product_name):
            return
        bill = await self._owned_bill(item.bill_id, user_id)
        await self.aliases.upsert_alias(
            raw_name=raw,
            index_id=index_id,
            shop_id=bill.shop_id,
            user_id=user_id,
            commit=False,
        )

    async def _owned_bill(self, bill_id: int, user_id: int) -> Bill:
        bill = await self.session.get(Bill, bill_id)
        if bill is None:
            raise ResourceNotFoundError("Bill", bill_id)
        if bill.user_id != user_id:
            raise BillAccessDeniedError(bill_id)
        return bill

    async def _owned_item(self, bill_id: int, item_id: int, user_id: int) -> BillItem:
        await self._owned_bill(bill_id, user_id)
        item = await self.session.scalar(
            select(BillItem)
            .options(joinedload(BillItem.index), joinedload(BillItem.candidate))
            .where(BillItem.id == item_id)
        )
        if item is None or item.bill_id != bill_id:
            raise ResourceNotFoundError("BillItem", item_id)
        return item
