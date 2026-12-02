from datetime import UTC, datetime
from types import SimpleNamespace

from src.product_candidates.schemas import ProductCandidateResponse


def test_candidate_response_includes_the_category_name() -> None:
    row = SimpleNamespace(
        id=6,
        representative_name="napój migdałowy 1l",
        user_confirmations=1,
        category_id=19,
        product_index_id=None,
        status="pending",
        created_at=datetime(2026, 12, 2, tzinfo=UTC),
        updated_at=datetime(2026, 12, 2, tzinfo=UTC),
        category=SimpleNamespace(id=19, name="Napoje"),
        product_index=None,
    )
    response = ProductCandidateResponse.model_validate(row)
    assert response.category is not None
    assert response.category.name == "Napoje"
