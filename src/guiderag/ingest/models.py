"""Data models passed between ingestion stages.

Each stage reads and writes these as JSON, so a stage can be re-run on its own and its
output inspected by hand.
"""

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Source(BaseModel):
    """One guideline document in the corpus manifest."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    title: str
    version: str
    publisher: str
    landing_page: HttpUrl
    url: HttpUrl
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    licence: str


class TocEntry(BaseModel):
    """A bookmark from the PDF outline, with its full breadcrumb path."""

    level: int = Field(ge=1)
    title: str
    page: int = Field(ge=1, description="1-based page where the section starts")
    path: list[str]


class ParsedPage(BaseModel):
    page: int = Field(ge=1)
    markdown: str


class ParsedDocument(BaseModel):
    """A PDF converted to per-page markdown, plus its outline."""

    doc_id: str
    title: str
    source_url: HttpUrl
    page_count: int
    toc: list[TocEntry]
    pages: list[ParsedPage]
    parser: str


class Chunk(BaseModel):
    """A retrievable unit of text with everything needed to cite it."""

    chunk_id: str
    doc_id: str
    doc_title: str
    section_path: list[str]
    page_start: int
    page_end: int
    kind: Literal["text", "table", "mixed"]
    text: str
    token_estimate: int
    chunker: str

    @property
    def context_header(self) -> str:
        """A short header that tells the embedder and the LLM where this text comes from."""
        section = " > ".join(self.section_path) if self.section_path else "Front matter"
        return f"{self.doc_title} | {section} | p. {self.page_start}"

    @property
    def contextualized_text(self) -> str:
        """The text to embed and index: header plus body."""
        return f"{self.context_header}\n\n{self.text}"
