"""Download source PDFs with checksum verification.

Downloads are idempotent (a verified file is not fetched again), atomic (a partial file
never appears under its final name) and verified (a changed upstream file is an error,
not a silent change to the corpus).
"""

import hashlib
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import httpx
import structlog

from guiderag.ingest.models import Source

log = structlog.get_logger(__name__)

PDF_MAGIC = b"%PDF-"
CHUNK_BYTES = 1 << 16


class DownloadStatus(StrEnum):
    CACHED = "cached"
    DOWNLOADED = "downloaded"
    UNPINNED = "unpinned"


@dataclass(frozen=True)
class DownloadResult:
    source_id: str
    path: Path
    sha256: str
    status: DownloadStatus


class ChecksumMismatchError(Exception):
    """The downloaded bytes do not match the checksum pinned in the manifest."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK_BYTES), b""):
            digest.update(block)
    return digest.hexdigest()


def download_source(
    source: Source, dest_dir: Path, client: httpx.Client, *, force: bool = False
) -> DownloadResult:
    """Fetch one source into dest_dir/<id>.pdf and verify it."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / f"{source.id}.pdf"

    if target.exists() and not force and source.sha256 is not None:
        existing = sha256_file(target)
        if existing == source.sha256:
            log.info("download.cached", source=source.id)
            return DownloadResult(source.id, target, existing, DownloadStatus.CACHED)

    tmp = target.with_suffix(".pdf.part")
    digest = hashlib.sha256()
    try:
        with client.stream("GET", str(source.url)) as res:
            res.raise_for_status()
            with tmp.open("wb") as f:
                first = True
                for block in res.iter_bytes(CHUNK_BYTES):
                    if first:
                        if not block.startswith(PDF_MAGIC):
                            ctype = res.headers.get("content-type")
                            msg = f"{source.id}: response is not a PDF ({ctype})"
                            raise ValueError(msg)
                        first = False
                    digest.update(block)
                    f.write(block)
        actual = digest.hexdigest()
        if source.sha256 is not None and actual != source.sha256:
            msg = f"{source.id}: expected sha256 {source.sha256}, got {actual}"
            raise ChecksumMismatchError(msg)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)

    status = DownloadStatus.DOWNLOADED if source.sha256 else DownloadStatus.UNPINNED
    if status is DownloadStatus.UNPINNED:
        log.warning("download.unpinned", source=source.id, sha256=actual)
    log.info("download.done", source=source.id, bytes=target.stat().st_size)
    return DownloadResult(source.id, target, actual, status)


def build_client(timeout_s: float = 60.0) -> httpx.Client:
    """An HTTP client that follows redirects and honours proxy settings from the environment.

    Retries live in `download_with_retries`, not in a custom transport: passing
    `transport=` to httpx.Client silently stops it reading HTTPS_PROXY and friends.
    """
    return httpx.Client(
        timeout=timeout_s,
        follow_redirects=True,
        headers={"User-Agent": "guiderag-ingest/0.1"},
    )


RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


def download_with_retries(
    source: Source,
    dest_dir: Path,
    client: httpx.Client,
    *,
    force: bool = False,
    attempts: int = 3,
    backoff_s: float = 2.0,
) -> DownloadResult:
    """Retry transient failures (network errors, 429 and 5xx) with exponential backoff.

    A checksum mismatch or a 4xx error is not transient, so it is raised at once.
    """
    for attempt in range(1, attempts + 1):
        try:
            return download_source(source, dest_dir, client, force=force)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in RETRYABLE_STATUS or attempt == attempts:
                raise
            error: Exception = exc
        except httpx.TransportError as exc:
            if attempt == attempts:
                raise
            error = exc
        delay = backoff_s * 2 ** (attempt - 1)
        log.warning(
            "download.retry", source=source.id, attempt=attempt, delay_s=delay, error=str(error)
        )
        time.sleep(delay)
    raise AssertionError("unreachable")  # pragma: no cover
