from src.auth.routes import router


def test_magic_link_rows_are_not_exposed_over_http() -> None:
    paths = {getattr(route, "path", "") for route in router.routes}
    assert not any("magic-links" in path for path in paths)
