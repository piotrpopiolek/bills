"""Shop name normalization: case, quotes, and empty input. No network."""

import pytest

from src.shops.normalization import normalize_shop_name


@pytest.mark.parametrize(
    ("raw_name", "expected"),
    [
        pytest.param("DINO POLSKA S.A.", "dino polska s.a.", id="receipt-dino"),
        pytest.param('"POIN" SP.Z O.O.', "poin sp. z o.o.", id="quotes-around-name"),
        pytest.param("„POIN” SP.Z O.O.", "poin sp. z o.o.", id="polish-quotes"),
        pytest.param("  ALDI  ", "aldi", id="trim"),
        pytest.param("ALDI Sp. z o.o.", "aldi sp. z o.o.", id="mixed-case-legal-form"),
        pytest.param("Aldi Sp. Z.o.o.", "aldi sp. z o.o.", id="dot-after-z"),
        pytest.param("Aldi Sp. z o. o.", "aldi sp. z o.o.", id="space-between-o"),
        pytest.param(
            "Aldi Sp. Z O.O. O.O.", "aldi sp. z o.o.", id="duplicated-o-o-ocr"
        ),
        pytest.param("ALDI SP.Z.O.O.", "aldi sp. z o.o.", id="compact-sp-z-o-o"),
        pytest.param("ALDI SP Z OO", "aldi sp. z o.o.", id="no-dots-sp-z-oo"),
        pytest.param("ALDI SP. Z 0.0.", "aldi sp. z o.o.", id="zero-for-o-ocr"),
        pytest.param("Aldi Sp. z o.o..", "aldi sp. z o.o.", id="trailing-double-dot"),
        pytest.param(
            "Aldi Sp. z o.o. Sp. z o.o.",
            "aldi sp. z o.o.",
            id="duplicated-full-sp-z-o-o",
        ),
        pytest.param(
            "Aldi Spółka z ograniczoną odpowiedzialnością",
            "aldi sp. z o.o.",
            id="full-polish-sp-z-o-o",
        ),
        pytest.param(
            "LIDL SP. Z O.O. SP.K.",
            "lidl sp. z o.o. sp. k.",
            id="compound-sp-z-o-o-sp-k",
        ),
        pytest.param(
            "LIDL SP. Z O.O. S.K.",
            "lidl sp. z o.o. sp. k.",
            id="compound-sp-z-o-o-s-k",
        ),
        pytest.param("DINO POLSKA S. A.", "dino polska s.a.", id="spaced-s-a"),
        pytest.param("DINO POLSKA SA", "dino polska s.a.", id="trailing-sa"),
        pytest.param("DINO POLSKA S.A. A.", "dino polska s.a.", id="duplicated-s-a"),
        pytest.param(
            "Piekarnia Kowalski Sp.j.", "piekarnia kowalski sp. j.", id="sp-j"
        ),
        pytest.param("Warzywniak Nowak S. C.", "warzywniak nowak s.c.", id="s-c"),
        pytest.param("ACME P. S. A.", "acme p.s.a.", id="p-s-a"),
        pytest.param("ACME S. K. A.", "acme s.k.a.", id="s-k-a"),
        pytest.param("Sklep ZOO", "sklep zoo", id="guard-zoo-untouched"),
        pytest.param(
            "Sport i rekreacja", "sport i rekreacja", id="guard-sport-untouched"
        ),
        pytest.param("Sklep dla psa", "sklep dla psa", id="guard-psa-untouched"),
        pytest.param("Sklep SPK", "sklep spk", id="guard-spk-untouched"),
        pytest.param("U.S.A. Market", "u.s.a. market", id="guard-usa-untouched"),
        pytest.param("SkLeP TeSt", "sklep test", id="lowercase"),
        pytest.param("\tsklep\n", "sklep", id="trim-tabs-and-newlines"),
        pytest.param('"sklep"', "sklep", id="double-quotes"),
        pytest.param("'sklep'", "sklep", id="single-quotes"),
        pytest.param(
            "'sklep' z 'cudzysłowami'",
            "sklep z cudzysłowami",
            id="quotes-between-words",
        ),
        pytest.param(
            "sklep   z   wieloma   spacjami",
            "sklep z wieloma spacjami",
            id="collapse-spaces",
        ),
        pytest.param("", "", id="empty"),
        pytest.param(None, "", id="none"),
        pytest.param("   ", "", id="blank"),
        pytest.param("\t\n\r", "", id="whitespace-only"),
        pytest.param("Żabka Polska S.A.", "żabka polska s.a.", id="receipt-zabka"),
        pytest.param(
            "Sklep z polskimi znakami: ąęćłńóśźż",
            "sklep z polskimi znakami: ąęćłńóśźż",
            id="polish-letters",
        ),
    ],
)
def test_normalize_shop_name(raw_name: str | None, expected: str) -> None:
    assert normalize_shop_name(raw_name) == expected


@pytest.mark.parametrize(
    "raw_name",
    [
        '  "DINO POLSKA" S.A.  ',
        "Aldi Sp. Z.o.o.",
        "Aldi Sp. Z O.O. O.O.",
        "LIDL SP. Z O.O. SP.K.",
        "Piekarnia Kowalski Sp.j.",
    ],
)
def test_normalize_shop_name_is_idempotent(raw_name: str) -> None:
    once = normalize_shop_name(raw_name)
    assert normalize_shop_name(once) == once
