import hashlib
from pathlib import Path

import httpx
import pytest

from guiderag.ingest.download import (
    ChecksumMismatchError,
    DownloadStatus,
    download_source,
    download_with_retries,
)
from guiderag.ingest.models import Source

PDF = b"%PDF-1.7\nfake pdf body\n%%EOF"
PDF_SHA = hashlib.sha256(PDF).hexdigest()


def client_returning(*responses: httpx.Response) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return queue.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def pinned(source: Source, sha: str = PDF_SHA) -> Source:
    return source.model_copy(update={"sha256": sha})


def test_downloads_and_verifies(tmp_path: Path, source: Source) -> None:
    client, _ = client_returning(httpx.Response(200, content=PDF))
    result = download_source(pinned(source), tmp_path, client)
    assert result.status is DownloadStatus.DOWNLOADED
    assert result.path.read_bytes() == PDF
    assert not list(tmp_path.glob("*.part"))


def test_verified_file_is_not_downloaded_again(tmp_path: Path, source: Source) -> None:
    (tmp_path / "test-doc.pdf").write_bytes(PDF)
    client, seen = client_returning()
    result = download_source(pinned(source), tmp_path, client)
    assert result.status is DownloadStatus.CACHED
    assert seen == []


def test_checksum_mismatch_fails_and_leaves_no_file(tmp_path: Path, source: Source) -> None:
    client, _ = client_returning(httpx.Response(200, content=PDF))
    with pytest.raises(ChecksumMismatchError):
        download_source(pinned(source, "0" * 64), tmp_path, client)
    assert list(tmp_path.iterdir()) == []


def test_non_pdf_response_is_rejected(tmp_path: Path, source: Source) -> None:
    client, _ = client_returning(httpx.Response(200, content=b"<html>login</html>"))
    with pytest.raises(ValueError, match="not a PDF"):
        download_source(pinned(source), tmp_path, client)
    assert list(tmp_path.iterdir()) == []


def test_unpinned_source_is_flagged(tmp_path: Path, source: Source) -> None:
    client, _ = client_returning(httpx.Response(200, content=PDF))
    result = download_source(source, tmp_path, client)
    assert result.status is DownloadStatus.UNPINNED
    assert result.sha256 == PDF_SHA


def test_transient_errors_are_retried(tmp_path: Path, source: Source) -> None:
    client, seen = client_returning(httpx.Response(503), httpx.Response(200, content=PDF))
    result = download_with_retries(pinned(source), tmp_path, client, backoff_s=0)
    assert result.status is DownloadStatus.DOWNLOADED
    assert len(seen) == 2


def test_client_errors_are_not_retried(tmp_path: Path, source: Source) -> None:
    client, seen = client_returning(httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        download_with_retries(pinned(source), tmp_path, client, backoff_s=0)
    assert len(seen) == 1
