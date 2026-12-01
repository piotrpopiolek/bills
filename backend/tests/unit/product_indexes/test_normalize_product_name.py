import pytest
from pydantic import ValidationError

from src.product_index_aliases.schemas import ProductIndexAliasCreate
from src.product_indexes.normalization import normalize_product_name
from src.product_indexes.schemas import ProductIndexCreate


def test_lowercase_keeps_polish_letters_and_one_space() -> None:
    assert normalize_product_name("NAPÓJ MIGDAŁOWY 1L C") == "napój migdałowy 1l c"
    assert normalize_product_name("ŁÓDŹ") == "łódź"


def test_trim_and_repeated_spaces_become_one_space() -> None:
    assert normalize_product_name("  BANAN   KG ") == "banan kg"
    assert normalize_product_name("banan\u00a0kg") == "banan kg"
    assert normalize_product_name("banan kg") == "banan kg"


def test_decimal_comma_and_percent_stay_readable() -> None:
    assert normalize_product_name("Mleko 3,2 %") == "mleko 3.2 %"


def test_a_missing_diacritic_is_not_invented() -> None:
    assert normalize_product_name("napoj") == "napoj"


def test_empty_result() -> None:
    assert normalize_product_name("   ") == ""
    assert normalize_product_name("!!!") == ""
    assert normalize_product_name(None) == ""


def test_catalog_and_alias_store_the_normalized_form() -> None:
    product = ProductIndexCreate(name="NAPÓJ MIGDAŁOWY 1L C")
    alias = ProductIndexAliasCreate(raw_name="Mleko 3,2 %", index_id=1)
    assert product.name == "napój migdałowy 1l c"
    assert alias.raw_name == "mleko 3.2 %"


def test_a_name_that_disappears_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ProductIndexCreate(name="!!!")
    with pytest.raises(ValidationError):
        ProductIndexAliasCreate(raw_name="---", index_id=1)
