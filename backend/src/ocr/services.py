import json
import logging
import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import google.generativeai as genai
from fastapi import UploadFile
from google.api_core import exceptions as google_exceptions
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from src.ocr.exceptions import (
    AIServiceError,
    ExtractionError,
    FileValidationError,
)
from src.ocr.reconciliation import reconcile_extracted_lines
from src.ocr.schemas import (
    LLMReceiptExtraction,
    OCRReceiptData,
)

logger = logging.getLogger(__name__)


def _should_retry_gemini_error(exception: BaseException) -> bool:
    """
    Sprawdza, czy błąd Gemini powinien być retryowany.

    NIE retryujemy:
    - InvalidArgument (błędne żądanie)
    - PermissionDenied (brak uprawnień)

    Retryujemy:
    - ResourceExhausted (429 Too Many Requests)
    - ServiceUnavailable (503)
    - InternalServerError (500)
    - DeadlineExceeded (Timeout)
    """
    if isinstance(
        exception,
        (
            google_exceptions.ResourceExhausted,
            google_exceptions.ServiceUnavailable,
            google_exceptions.InternalServerError,
            google_exceptions.DeadlineExceeded,
            google_exceptions.Aborted,
        ),
    ):
        logger.warning(f"Gemini API error (will retry): {str(exception)}")
        return True

    return False


class OCRService:
    """
    Service for extracting structured data from receipt images using Gemini 1.5 Flash.
    """

    # Magic bytes dla obsługiwanych formatów obrazów
    ALLOWED_MAGIC_BYTES = {
        b"\xff\xd8\xff": "image/jpeg",
        b"\x89\x50\x4e\x47": "image/png",
        b"\x52\x49\x46\x46": "image/webp",
    }

    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

    def __init__(self, model: Any) -> None:
        self.model = model

    async def extract_data(self, file: UploadFile) -> OCRReceiptData:
        """
        Główna metoda ekstrakcji danych z paragonu.

        Args:
            file: UploadFile z obrazem paragonu

        Returns:
            OCRReceiptData z wyekstrahowanymi danymi

        Raises:
            FileValidationError: Jeśli plik jest nieprawidłowy
            ExtractionError: Jeśli ekstrakcja się nie powiodła
            AIServiceError: Jeśli wystąpił błąd komunikacji z AI
        """
        logger.info("OCR extraction started", extra={"file_name": file.filename})

        # 1. Walidacja pliku
        mime_type = await self._validate_file(file)

        # 2. Przygotowanie obrazu (bytes)
        image_part = await self._prepare_image_part(file, mime_type)

        # Gemini przyjmuje listę [text_prompt, image_part]
        prompt_parts = self._build_prompt_parts(image_part)

        # 4. Wywołanie Gemini z retry
        try:
            llm_response = await self._call_gemini_with_retry(prompt_parts)
        except Exception as e:
            logger.error("Gemini API error", exc_info=True, extra={"error": str(e)})
            raise AIServiceError(f"Błąd komunikacji z Gemini API: {str(e)}") from e

        # 5. Parsowanie i walidacja odpowiedzi
        try:
            result = self._parse_response(llm_response)
            logger.info(
                "Gemini response parsed successfully", extra={"response": result}
            )
        except Exception as e:
            logger.error(
                "Failed to parse Gemini response",
                exc_info=True,
                extra={"error": str(e)},
            )
            raise ExtractionError(
                f"Nie udało się przetworzyć odpowiedzi z Gemini: {str(e)}"
            ) from e

        logger.info(
            "OCR extraction completed",
            extra={
                "items_count": len(result.items),
                "shop_name": result.shop_name,
            },
        )

        return result

    async def _validate_file(self, file: UploadFile) -> str:
        """
        Waliduje plik: magic bytes, rozmiar, MIME type.

        Returns:
            Wykryty typ MIME

        Raises:
            FileValidationError: Jeśli walidacja się nie powiedzie
        """
        # Sprawdzenie magic bytes
        file_bytes = await file.read()
        await file.seek(0)  # Reset dla dalszego przetwarzania

        if len(file_bytes) < 4:
            raise FileValidationError("Plik jest zbyt mały lub uszkodzony")

        magic_bytes = file_bytes[:4]
        mime_type = None
        for magic, mime in self.ALLOWED_MAGIC_BYTES.items():
            if magic_bytes.startswith(magic):
                mime_type = mime
                break

        if not mime_type:
            raise FileValidationError("Invalid file format. Allowed: JPEG, PNG, WEBP")

        # Sprawdzenie rozmiaru
        if len(file_bytes) > self.MAX_FILE_SIZE:
            raise FileValidationError(
                f"File too large. Max size: {self.MAX_FILE_SIZE / (1024 * 1024)}MB"
            )

        return mime_type

    async def _prepare_image_part(
        self, file: UploadFile, mime_type: str
    ) -> dict[str, Any]:
        """
        Przygotowuje część obrazu dla Gemini.

        Args:
            file: UploadFile z obrazem
            mime_type: Typ MIME obrazu

        Returns:
            Słownik z danymi obrazu zgodny z API Gemini
        """
        file_bytes = await file.read()
        await file.seek(0)

        return {"mime_type": mime_type, "data": file_bytes}

    def _build_prompt_parts(self, image_part: dict[str, Any]) -> list[Any]:
        """
        Konstruuje części promptu dla Gemini.
        """
        system_prompt = """You are an expert OCR system specialized in reading Polish retail receipts (paragony fiskalne).

Your task is to transcribe the receipt literally in the exact order printed on the tape. Do NOT perform arithmetic, do NOT subtract discounts, and do NOT recalculate unit prices.

Extract the following information:
1. Shop name and address in strict order: "Shop name, ul. Example Street 123, 00-000 Example City"
   - Use standard Polish legal form abbreviations without repeating parts (e.g., "Sp. z o.o.", "S.A.", "Sp. k.", "Sp. j.", "S.C.")
2. Purchase date and time: Extract the date and time exactly as shown on the receipt.
   - Preferred format: ISO 8601 (YYYY-MM-DDTHH:MM:SS) or YYYY-MM-DD HH:MM
   - Alternative formats accepted: DD/MM/YYYY HH:MM, DD.MM.YYYY HH:MM
   - If only date is available, use YYYY-MM-DD format
   - If date/time is not found or unclear, set to null
3. Ordered list of receipt lines (`items`) in the exact vertical order printed on the tape:
   - For each purchased product line:
     - `line_type`: "item"
     - `name`: Product name exactly as written on the receipt
     - `quantity`: Quantity (default 1.0 if not specified)
     - `unit_price`: Regular unit price printed on that line (null if not printed)
     - `total_price`: Line total exactly as printed on that sale line (before any separate OPUST/RABAT line beneath it)
     - `category_suggestion`: Common Polish grocery category (e.g., "Nabiał", "Pieczywo", "Owoce", "Mięso", "Napoje")
     - `confidence_score`: 0.0-1.0 based on text clarity
   - For each item or basket discount line printed on the tape (e.g., "OPUST MASLO EKSTRA 200G C -3,00", "Rabat promocyjny -3,50", "RABAT LIDL PLUS -1,50"):
     - `line_type`: "discount"
     - `name`: Exact discount line text as printed
     - `quantity`: 1.0
     - `unit_price`: null
     - `total_price`: Discount amount as printed (negative or positive; do NOT subtract it from the item above)
     - `category_suggestion`: null
     - `confidence_score`: 0.0-1.0 based on text clarity
4. `printed_discounts_total`: If the receipt footer prints a discount summary line (e.g., "OPUSTY ŁĄCZNIE -3,00", "RAZEM RABAT", "TWÓJ RABAT", "ZAOSZCZĘDZONO"), put that summary number here (as a positive number) and do NOT include that summary line inside `items`. Otherwise null.
5. `total_amount`: Final amount paid ("SUMA PLN").
6. `currency`: Currency (default "PLN").

Rules:
- Transcribe numbers exactly as printed on each line; never do the math yourself.
- Keep sale lines and OPUST/RABAT lines in exact top-to-bottom receipt order.
- Never put "OPUSTY ŁĄCZNIE" / "RAZEM RABAT" / "ZAOSZCZĘDZONO" footer summaries inside `items`.
- Sale item quantity and prices are positive numbers; discount lines may carry the printed negative amount.
- If information is unclear, set confidence_score < 0.8.
- If date/time is not found, set to null.
"""
        return [system_prompt, image_part]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception(_should_retry_gemini_error),
        reraise=True,
    )
    async def _call_gemini_with_retry(self, parts: list[Any]) -> LLMReceiptExtraction:
        """
        Wywołuje Gemini API z automatycznym retry.
        """
        try:
            # FIX: Gemini API nie obsługuje pola "default" w schemacie JSON Schema,
            # które Pydantic generuje domyślnie. Musimy ręcznie wyczyścić schemat.
            schema = LLMReceiptExtraction.model_json_schema()
            self._sanitize_schema(schema)

            # Użycie response_schema w generation_config dla Structured Output
            response = await self.model.generate_content_async(
                parts,
                generation_config=genai.GenerationConfig(  # type: ignore[attr-defined]
                    response_mime_type="application/json",
                    response_schema=schema,  # Przekazujemy słownik, nie klasę
                ),
            )

            if not response.text:
                raise AIServiceError("Gemini zwróciło pustą odpowiedź")

            # Parsowanie JSON response do Pydantic model
            # Gemini zwraca tekst JSON zgodny ze schematem
            parsed_data = json.loads(response.text)
            return LLMReceiptExtraction.model_validate(parsed_data)

        except json.JSONDecodeError as e:
            logger.error(
                f"Failed to parse Gemini JSON response: {str(e)}", exc_info=True
            )
            raise AIServiceError(
                f"Nieprawidłowa odpowiedź JSON z Gemini API: {str(e)}"
            ) from e
        except Exception:
            # Tenacity obsłuży wyjątki z _should_retry_gemini_error, inne polecą wyżej
            raise

    def _sanitize_schema(self, schema: dict[str, Any]) -> None:
        """
        Czyści JSON Schema pod wymagania API Gemini (Protobuf):
        - rozwija $defs/$ref przez inlining,
        - zamienia Pydanticowe anyOf(T | null) na T + nullable=True,
        - usuwa nieobsługiwane klucze ('default', 'title', 'additionalProperties').
        Działa rekurencyjnie (mutuje słownik).
        """
        if isinstance(schema, dict):
            defs = schema.pop("$defs", {})
            if defs:
                self._resolve_refs(schema, defs)

            any_of = schema.pop("anyOf", None)
            if isinstance(any_of, list):
                non_null = [
                    branch
                    for branch in any_of
                    if not (isinstance(branch, dict) and branch.get("type") == "null")
                ]
                has_null = len(non_null) < len(any_of)
                if len(non_null) == 1 and isinstance(non_null[0], dict):
                    schema.update(non_null[0])
                    if has_null:
                        schema["nullable"] = True

            for key in ["default", "title", "additionalProperties"]:
                if key in schema:
                    del schema[key]

            for value in schema.values():
                self._sanitize_schema(value)
        elif isinstance(schema, list):
            for item in schema:
                self._sanitize_schema(item)

    def _resolve_refs(self, schema: Any, defs: dict[str, Any]) -> None:
        """
        Rekurencyjnie zamienia $ref na definicje z $defs (inlining).
        Gemini nie obsługuje $ref/$defs w JSON Schema.
        """
        if isinstance(schema, dict):
            if "$ref" in schema:
                ref_name = schema.pop("$ref").split("/")[-1]
                if ref_name in defs:
                    # Skopiuj definicję w miejsce referencji
                    schema.update(defs[ref_name])
                    # Kontynuuj rekurencyjne rozwiązywanie wewnątrz wklejonej definicji
                    self._resolve_refs(schema, defs)

            for _key, value in schema.items():
                self._resolve_refs(value, defs)
        elif isinstance(schema, list):
            for item in schema:
                self._resolve_refs(item, defs)

    def _parse_date(self, date_str: str) -> datetime | None:
        """
        Parsuje datę z różnych formatów używanych przez LLM.

        Obsługiwane formaty:
        - ISO 8601: 2026-01-09T19:19:00, 2026-01-09T19:19:00Z, 2026-01-09T19:19:00+00:00
        - DD/MM/YYYY HH:MM: 09/01/2026 19:19
        - DD.MM.YYYY HH:MM: 09.01.2026 19:19
        - DD-MM-YYYY HH:MM: 09-01-2026 19:19
        - YYYY-MM-DD HH:MM: 2026-01-09 19:19

        Returns:
            datetime object lub None jeśli parsowanie się nie powiodło
        """
        if not date_str or not date_str.strip():
            return None

        date_str = date_str.strip()

        # Próba 1: ISO 8601 format (najczęstszy)
        try:
            # Obsługa 'Z' na końcu (UTC)
            if date_str.endswith("Z"):
                date_str = date_str.replace("Z", "+00:00")
            return datetime.fromisoformat(date_str)
        except ValueError:
            pass

        # Próba 2: DD/MM/YYYY HH:MM lub DD.MM.YYYY HH:MM lub DD-MM-YYYY HH:MM
        # Wzorzec: DD/MM/YYYY HH:MM lub DD.MM.YYYY HH:MM lub DD-MM-YYYY HH:MM
        patterns = [
            (
                r"(\d{2})[/.-](\d{2})[/.-](\d{4})\s+(\d{1,2}):(\d{2})",
                "DD/MM/YYYY HH:MM",
            ),
            (
                r"(\d{4})[/.-](\d{2})[/.-](\d{2})\s+(\d{1,2}):(\d{2})",
                "YYYY-MM-DD HH:MM",
            ),
        ]

        for pattern, format_name in patterns:
            match = re.match(pattern, date_str)
            if match:
                try:
                    if format_name == "DD/MM/YYYY HH:MM":
                        day, month, year, hour, minute = match.groups()
                    else:  # YYYY-MM-DD HH:MM
                        year, month, day, hour, minute = match.groups()

                    return datetime(
                        year=int(year),
                        month=int(month),
                        day=int(day),
                        hour=int(hour),
                        minute=int(minute),
                        tzinfo=UTC,
                    )
                except (ValueError, TypeError) as e:
                    logger.debug(f"Failed to parse date with pattern {pattern}: {e}")
                    continue

        # Próba 3: Tylko data bez czasu (różne formaty)
        date_only_patterns = [
            (r"(\d{2})[/.-](\d{2})[/.-](\d{4})", "DD/MM/YYYY"),
            (r"(\d{4})[/.-](\d{2})[/.-](\d{2})", "YYYY-MM-DD"),
        ]

        for pattern, format_name in date_only_patterns:
            match = re.match(pattern, date_str)
            if match:
                try:
                    if format_name == "DD/MM/YYYY":
                        day, month, year = match.groups()
                    else:  # YYYY-MM-DD
                        year, month, day = match.groups()

                    return datetime(
                        year=int(year),
                        month=int(month),
                        day=int(day),
                        hour=0,
                        minute=0,
                        tzinfo=UTC,
                    )
                except (ValueError, TypeError) as e:
                    logger.debug(
                        f"Failed to parse date-only with pattern {pattern}: {e}"
                    )
                    continue

        logger.warning(f"Failed to parse date in any known format: {date_str}")
        return None

    def _parse_response(self, llm_response: LLMReceiptExtraction) -> OCRReceiptData:
        """
        Konwertuje surowe LLMReceiptExtraction na uzgodnione OCRReceiptData.
        """
        total_amount = Decimal(str(llm_response.total_amount))
        printed_discounts_total = (
            Decimal(str(llm_response.printed_discounts_total))
            if llm_response.printed_discounts_total is not None
            else None
        )
        reconciled = reconcile_extracted_lines(
            llm_response.items,
            total_amount=total_amount,
            printed_discounts_total=printed_discounts_total,
        )

        # Parsowanie daty z różnych formatów
        date = None
        if llm_response.date:
            date = self._parse_date(llm_response.date)
            if date is None:
                logger.warning(
                    f"Failed to parse date from LLM response: {llm_response.date}"
                )

        return OCRReceiptData(
            shop_name=llm_response.shop_name,
            shop_address=llm_response.shop_address,
            date=date,
            total_amount=total_amount,
            printed_discounts_total=reconciled.printed_discounts_total,
            unallocated_discount=reconciled.unallocated_discount,
            items=reconciled.items,
            currency=llm_response.currency,
        )
