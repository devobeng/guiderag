"""Convert a guideline PDF to per-page markdown plus its outline.

PyMuPDF4LLM keeps headings (as markdown #), tables (as markdown pipe tables) and
reading order. The PDF outline (bookmarks) gives an authoritative section hierarchy,
which is more reliable than guessing heading levels from font sizes.
"""

import re
from pathlib import Path

import pymupdf
import pymupdf4llm
import structlog

from guiderag.ingest.models import ParsedDocument, ParsedPage, Source, TocEntry

log = structlog.get_logger(__name__)

PARSER_NAME = f"pymupdf4llm-{pymupdf4llm.__version__}"

# Glyph bullets in some WHO PDFs come out as "- [ " (read as an empty checkbox).
_BROKEN_BULLET = re.compile(r"^(\s*)- \[ (?=\S)", re.MULTILINE)
# Bold markers inside headings add nothing and break heading matching.
_HEADING_LINE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)
_NUMBERED_TITLE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s")
_NOT_A_SECTION = re.compile(r"^(fig\.?|figure|table|box)\s*[A-Z]?\d", re.IGNORECASE)
_MANY_BLANK_LINES = re.compile(r"\n{3,}")
_TRAILING_SPACES = re.compile(r"[ \t]+$", re.MULTILINE)


def clean_title(title: str) -> str:
    """Normalise whitespace in an outline title ("1\\tIntroduction " -> "1 Introduction")."""
    return " ".join(title.split())


def clean_markdown(text: str) -> str:
    """Fix known extraction artefacts without changing the content."""
    text = _BROKEN_BULLET.sub(r"\1- ", text)
    text = _HEADING_LINE.sub(lambda m: f"{m.group(1)} {m.group(2).replace('**', '').strip()}", text)
    text = _TRAILING_SPACES.sub("", text)
    text = _MANY_BLANK_LINES.sub("\n\n", text)
    return text.strip()


def build_toc(raw_toc: list[list[object]]) -> list[TocEntry]:
    """Turn PyMuPDF's flat [level, title, page] list into entries with breadcrumb paths.

    Real outlines are messy, so three repairs are applied:

    - Hidden Word bookmarks ("_GoBack"), figure and table bookmarks, and the copyright
      line are dropped: they are not sections.
    - A numbered title sets its own level from its numbering ("3.4 Drug classes" is level
      2), because some PDFs store wrong bookmark levels (a staircase of 2, 3, 4, 5, 5...).
    - Skipped levels are tolerated: the path is built from the nearest shallower ancestors.
    """
    entries: list[TocEntry] = []
    stack: list[tuple[int, str]] = []
    for item in raw_toc:
        level, title, page = int(str(item[0])), clean_title(str(item[1])), int(str(item[2]))
        if page < 1 or not title or title.startswith(("_", "©")) or _NOT_A_SECTION.match(title):
            continue
        numbered = _NUMBERED_TITLE.match(title)
        if numbered:
            level = numbered.group(1).count(".") + 1
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        entries.append(TocEntry(level=level, title=title, page=page, path=[t for _, t in stack]))
    return entries


def parse_pdf(path: Path, source: Source) -> ParsedDocument:
    """Parse one PDF. Page headers and footers are dropped; OCR is off (born-digital PDFs)."""
    with pymupdf.open(path) as doc:  # type: ignore[no-untyped-call]  # pymupdf is untyped here
        toc = build_toc(doc.get_toc(simple=True))
        page_chunks = pymupdf4llm.to_markdown(
            doc,
            page_chunks=True,
            header=False,
            footer=False,
            use_ocr=False,
            show_progress=False,
        )
        page_count = doc.page_count

    pages = [
        ParsedPage(
            page=int(chunk["metadata"]["page_number"]), markdown=clean_markdown(chunk["text"])
        )
        for chunk in page_chunks
    ]
    log.info("parse.done", source=source.id, pages=len(pages), toc_entries=len(toc))
    return ParsedDocument(
        doc_id=source.id,
        title=source.title,
        source_url=source.url,
        page_count=page_count,
        toc=toc,
        pages=pages,
        parser=PARSER_NAME,
    )
