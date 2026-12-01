"""Test doubles that do not open a database or the network."""

from collections.abc import Awaitable, Callable

import pytest

from src.product_indexes.models import PRODUCT_INDEX_EMBEDDING_DIMENSIONS

FROZEN_PRODUCT_EMBEDDING = [0.25] * PRODUCT_INDEX_EMBEDDING_DIMENSIONS


class FrozenProductNameEmbedder:
    def __init__(self, vector: list[float] | None = None) -> None:
        self.vector = list(FROZEN_PRODUCT_EMBEDDING if vector is None else vector)
        self.calls: list[str] = []
        self.tasks: list[str] = []

    async def embed_name(
        self,
        name: str,
        *,
        task_type: str = "retrieval_document",
        before_attempt: Callable[[], Awaitable[None]] | None = None,
        on_attempt: Callable[[int], Awaitable[None]] | None = None,
    ) -> list[float]:
        if before_attempt is not None:
            await before_attempt()
        self.calls.append(name)
        self.tasks.append(task_type)
        if on_attempt is not None:
            await on_attempt(0)
        return list(self.vector)


class RecordingProductNameEmbedder:
    """Stands in for Gemini embeddings and remembers each name."""

    calls: list[str] = []

    async def embed_name(
        self,
        name: str,
        *,
        task_type: str = "retrieval_document",
        before_attempt: Callable[[], Awaitable[None]] | None = None,
        on_attempt: Callable[[int], Awaitable[None]] | None = None,
    ) -> list[float]:
        del task_type, before_attempt, on_attempt
        type(self).calls.append(name)
        return list(FROZEN_PRODUCT_EMBEDDING)


def install_silent_models(
    monkeypatch: pytest.MonkeyPatch,
) -> type[RecordingProductNameEmbedder]:
    """Route catalog embeddings to a recording double. A generative call fails the test."""
    RecordingProductNameEmbedder.calls = []
    monkeypatch.setattr(
        "src.product_indexes.gemini_embedding.GeminiProductNameEmbedder",
        RecordingProductNameEmbedder,
    )

    class GenerativeModel:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            raise AssertionError("generative model")

    monkeypatch.setattr("src.ai.service.genai.GenerativeModel", GenerativeModel)
    monkeypatch.setattr("src.ocr.services.genai.GenerativeModel", GenerativeModel)
    return RecordingProductNameEmbedder
