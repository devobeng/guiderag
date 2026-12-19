from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import PostgresDsn

from guiderag.api.app import create_app
from guiderag.config import Settings


@pytest.fixture
def unreachable_db_settings() -> Settings:
    # Port 1 is never a Postgres server, so readiness must report degraded.
    return Settings(env="test", database_url=PostgresDsn("postgresql://u:p@127.0.0.1:1/none"))


@pytest.fixture
def client(unreachable_db_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(unreachable_db_settings)) as c:
        yield c
