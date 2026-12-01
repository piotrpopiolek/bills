"""One stored form for a product name. The same function is used on write and on lookup."""

import re
import unicodedata

_DECIMAL_COMMA = re.compile(r"(\d),(\d)")
_WHITESPACE = re.compile(r"\s+")


def normalize_product_name(name: str | None) -> str:
    """Lowercase, one space between words, Polish letters kept."""
    if not name:
        return ""
    text = unicodedata.normalize("NFC", name).lower()
    text = _DECIMAL_COMMA.sub(r"\1.\2", text)
    text = _WHITESPACE.sub(" ", text).strip()
    text = "".join(
        char if char.isalpha() or char.isdigit() or char in ".% " else ""
        for char in text
    )
    return _WHITESPACE.sub(" ", text).strip()
