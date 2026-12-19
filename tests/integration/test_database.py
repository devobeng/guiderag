import os

import pytest
from fastapi.testclient import TestClient
from pydantic import PostgresDsn

from guiderag.api.app import create_app
from guiderag.config import Settings

pytestmark = pytest.mark.integration

DB_URL = os.environ.get("GUIDERAG_DATABASE_URL")


@pytest.mark.skipif(DB_URL is None, reason="GUIDERAG_DATABASE_URL not set")
def test_readyz_is_ok_with_a_live_database() -> None:
    settings = Settings(env="test", database_url=PostgresDsn(str(DB_URL)))
    with TestClient(create_app(settings)) as c:
        res = c.get("/readyz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": True}
