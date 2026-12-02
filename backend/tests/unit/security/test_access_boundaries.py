from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from src.deps import require_admin
from src.telegram.routes import telegram_webhook
from src.users.routes import router as users_router


def test_ordinary_user_is_not_an_administrator() -> None:
    user = SimpleNamespace(is_admin=False)
    with pytest.raises(HTTPException) as raised:
        import asyncio

        asyncio.run(require_admin(user))  # type: ignore[arg-type]
    assert raised.value.status_code == 403


def test_user_directory_is_not_exposed() -> None:
    paths = {getattr(route, "path", "") for route in users_router.routes}
    assert paths == {"/me"}


def test_webhook_without_a_secret_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.config import settings

    monkeypatch.setattr(settings, "TELEGRAM_WEBHOOK_SECRET", "")

    async def call() -> None:
        await telegram_webhook(
            request=None, session=None, x_telegram_bot_api_secret_token=None
        )  # type: ignore[arg-type]

    with pytest.raises(HTTPException) as raised:
        import asyncio

        asyncio.run(call())
    assert raised.value.status_code == 503
