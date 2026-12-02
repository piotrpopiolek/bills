"""The first account may edit the catalog when no administrator exists."""

from types import SimpleNamespace

from src.users.admin_bootstrap import grant_admin_when_missing
from src.users.models import User


class _Session:
    def __init__(self, admin_id: int | None) -> None:
        self.admin_id = admin_id
        self.committed = False
        self.unlocked = False

    async def execute(self, _stmt: object, _params: object | None = None) -> None:
        statement = str(_stmt)
        if "pg_advisory_unlock" in statement:
            self.unlocked = True

    async def scalar(self, _stmt: object) -> int | None:
        return self.admin_id

    async def commit(self) -> None:
        self.committed = True


async def test_the_first_account_becomes_the_administrator() -> None:
    user = SimpleNamespace(id=4, is_admin=False)
    session = _Session(None)

    await grant_admin_when_missing(session, user)  # type: ignore[arg-type]

    assert user.is_admin is True
    assert session.committed is True
    assert session.unlocked is True


async def test_a_later_account_stays_ordinary() -> None:
    user = SimpleNamespace(id=5, is_admin=False)
    session = _Session(1)

    await grant_admin_when_missing(session, user)  # type: ignore[arg-type]

    assert user.is_admin is False
    assert session.committed is False
    assert session.unlocked is True


async def test_an_administrator_is_not_checked_again() -> None:
    user = User(id=6, external_id=6, is_active=True, is_admin=True)
    session = _Session(None)

    await grant_admin_when_missing(session, user)  # type: ignore[arg-type]

    assert session.committed is False
    assert session.unlocked is False
