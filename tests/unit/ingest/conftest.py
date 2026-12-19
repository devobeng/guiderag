from pathlib import Path

import pytest

from guiderag.ingest.models import ParsedDocument, ParsedPage, Source, TocEntry


@pytest.fixture
def source() -> Source:
    return Source(
        id="test-doc",
        title="Test guideline",
        version="2026-01-01",
        publisher="Test",
        landing_page="https://example.org/doc",  # type: ignore[arg-type]
        url="https://example.org/doc.pdf",  # type: ignore[arg-type]
        sha256=None,
        licence="CC BY",
    )


def make_doc(pages: list[str], toc: list[TocEntry] | None = None) -> ParsedDocument:
    return ParsedDocument(
        doc_id="test-doc",
        title="Test guideline",
        source_url="https://example.org/doc.pdf",  # type: ignore[arg-type]
        page_count=len(pages),
        toc=toc or [],
        pages=[ParsedPage(page=i + 1, markdown=md) for i, md in enumerate(pages)],
        parser="test",
    )


@pytest.fixture
def manifest_path(tmp_path: Path) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(
        """
sources:
  - id: doc-a
    title: A
    version: "1"
    publisher: P
    landing_page: https://example.org/a
    url: https://example.org/a.pdf
    licence: CC BY
""",
        encoding="utf-8",
    )
    return path
