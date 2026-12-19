from fastapi.testclient import TestClient

from guiderag import __version__


def test_healthz_reports_ok_and_version(client: TestClient) -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "version": __version__}


def test_readyz_is_503_when_database_is_down(client: TestClient) -> None:
    res = client.get("/readyz")
    assert res.status_code == 503
    assert res.json() == {"status": "degraded", "database": False}


def test_request_id_is_echoed_when_given(client: TestClient) -> None:
    res = client.get("/healthz", headers={"x-request-id": "abc123"})
    assert res.headers["x-request-id"] == "abc123"


def test_request_id_is_generated_when_missing(client: TestClient) -> None:
    res = client.get("/healthz")
    assert len(res.headers["x-request-id"]) == 32
