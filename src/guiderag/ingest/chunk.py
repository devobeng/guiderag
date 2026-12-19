"""Heading-aware chunking, version 1.

Rules, in priority order:

1. A chunk never crosses a section boundary, so every chunk has one section path.
2. Tables are never split mid-row. A table too large for one chunk is split by rows,
   and every part repeats the header row so it still makes sense on its own.
3. Text is packed up to ``max_tokens``. When a chunk fills up, the next one starts with
   a short overlap from the end of the previous one, so a sentence that depends on the
   one before it is still retrievable.
4. Sections that are noise for question answering (references, abbreviations, contents,
   contributor lists) are dropped.
5. A very small chunk is merged with a neighbouring sibling (same parent section) when
   the result still fits, so short sub-sections like a list of drug classes are not left
   as fragments too small to retrieve well.

Token counts are estimated as characters / 4. That is close enough for sizing chunks;
swap in the embedding model's tokenizer once it is chosen.
"""

import hashlib
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from guiderag.ingest.models import Chunk, ParsedDocument, TocEntry

CHUNKER_NAME = "heading-v1"

BlockKind = Literal["heading", "text", "table"]

_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}")
_SENTENCE_END = re.compile(r"(?<=[.!?;:])\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_LEADING_NUMBER = re.compile(r"^[\d.\s]+")


@dataclass(frozen=True)
class ChunkerConfig:
    max_tokens: int = 500
    overlap_tokens: int = 60
    min_tokens: int = 40
    exclude_sections: tuple[str, ...] = (
        "references",
        "acknowledgements",
        "abbreviations",
        "acronyms and abbreviations",
        "contents",
        "sections",
        "contributors and interests",
        "contact",
    )

    def __post_init__(self) -> None:
        if not 0 <= self.overlap_tokens < self.max_tokens:
            msg = "overlap_tokens must be >= 0 and smaller than max_tokens"
            raise ValueError(msg)


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    page: int


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def normalise(text: str) -> str:
    """Lowercase and reduce to alphanumerics, for matching headings to outline titles."""
    return _NON_ALNUM.sub(" ", text.lower().replace("*", "")).strip()


def split_blocks(markdown: str, page: int) -> list[Block]:
    """Split one page of markdown into headings, paragraphs and whole tables."""
    blocks: list[Block] = []
    para: list[str] = []
    table: list[str] = []

    def flush_para() -> None:
        if para:
            blocks.append(Block("text", "\n".join(para).strip(), page))
            para.clear()

    def flush_table() -> None:
        if table:
            blocks.append(Block("table", "\n".join(table).strip(), page))
            table.clear()

    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            flush_para()
            table.append(stripped)
            continue
        flush_table()
        if not stripped:
            flush_para()
        elif _HEADING.match(stripped):
            flush_para()
            blocks.append(Block("heading", stripped, page))
        else:
            para.append(stripped)
    flush_para()
    flush_table()
    return [b for b in blocks if b.text]


def _heading_text(block: Block) -> str:
    match = _HEADING.match(block.text)
    text = match.group(2) if match else block.text
    return " ".join(text.replace("**", "").strip("_* ").split())


def _heading_level(block: Block) -> int:
    match = _HEADING.match(block.text)
    return len(match.group(1)) if match else 1


@dataclass
class SectionTracker:
    """Keeps track of the section path while walking pages in order.

    With an outline, a heading is matched to the outline entries that start on the same
    page. A heading that is not in the outline becomes a sub-section of the current
    outline entry. Outline entries whose heading was never seen take effect at the end of
    their page. Without an outline, markdown heading levels build the path.
    """

    toc: list[TocEntry]
    _by_page: dict[int, list[TocEntry]] = field(init=False)
    _pending: list[TocEntry] = field(init=False, default_factory=list)
    _toc_path: list[str] = field(init=False, default_factory=list)
    _sub: str | None = field(init=False, default=None)
    _md_stack: list[tuple[int, str]] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self._by_page = defaultdict(list)
        for entry in self.toc:
            self._by_page[entry.page].append(entry)

    @property
    def path(self) -> list[str]:
        if not self.toc:
            return [title for _, title in self._md_stack]
        return [*self._toc_path, self._sub] if self._sub else list(self._toc_path)

    def start_page(self, page: int) -> None:
        self._pending = list(self._by_page.get(page, []))

    def on_heading(self, block: Block) -> list[str]:
        text = _heading_text(block)
        if not self.toc:
            level = _heading_level(block)
            while self._md_stack and self._md_stack[-1][0] >= level:
                self._md_stack.pop()
            self._md_stack.append((level, text))
            return self.path

        wanted = normalise(text)
        for i, entry in enumerate(self._pending):
            title = normalise(entry.title)
            close = len(wanted) >= 8 and (title.startswith(wanted) or wanted.startswith(title))
            if wanted == title or close:
                self._toc_path, self._sub = entry.path, None
                del self._pending[: i + 1]
                return self.path
        self._sub = text
        return self.path

    def end_page(self) -> None:
        if self._pending:
            self._toc_path, self._sub = self._pending[-1].path, None
            self._pending = []


def _split_table(block: Block, max_tokens: int) -> list[Block]:
    lines = block.text.splitlines()
    has_header = len(lines) > 2 and _TABLE_SEPARATOR.match(lines[1]) is not None
    header = lines[:2] if has_header else []
    rows = lines[2:] if has_header else lines
    parts: list[Block] = []
    current: list[str] = []
    for row in rows:
        candidate = "\n".join([*header, *current, row])
        if current and estimate_tokens(candidate) > max_tokens:
            parts.append(Block("table", "\n".join([*header, *current]), block.page))
            current = []
        current.append(row)
    if current:
        parts.append(Block("table", "\n".join([*header, *current]), block.page))
    return parts


def _split_text(block: Block, max_tokens: int) -> list[Block]:
    max_chars = max_tokens * 4
    pieces: list[str] = []
    for sentence in _SENTENCE_END.split(block.text):
        # A single "sentence" longer than a chunk (a run-on list) is hard-split.
        pieces.extend(sentence[i : i + max_chars] for i in range(0, len(sentence), max_chars))
    parts: list[Block] = []
    current = ""
    for piece in pieces:
        candidate = f"{current} {piece}".strip()
        if current and estimate_tokens(candidate) > max_tokens:
            parts.append(Block("text", current, block.page))
            current = piece
        else:
            current = candidate
    if current:
        parts.append(Block("text", current, block.page))
    return parts


def split_oversized(block: Block, max_tokens: int) -> list[Block]:
    if estimate_tokens(block.text) <= max_tokens:
        return [block]
    if block.kind == "table":
        return _split_table(block, max_tokens)
    return _split_text(block, max_tokens)


def _overlap_tail(blocks: list[Block], overlap_tokens: int) -> list[Block]:
    """The last sentences of the last text block, up to overlap_tokens. Tables never overlap."""
    if overlap_tokens == 0 or not blocks or blocks[-1].kind != "text":
        return []
    last = blocks[-1]
    tail = ""
    for sentence in reversed(_SENTENCE_END.split(last.text)):
        candidate = f"{sentence} {tail}".strip()
        if estimate_tokens(candidate) > overlap_tokens:
            break
        tail = candidate
    return [Block("text", tail, last.page)] if tail else []


def _is_excluded(path: list[str], config: ChunkerConfig) -> bool:
    if not path:
        return False
    top = normalise(_LEADING_NUMBER.sub("", path[0]))
    return top in config.exclude_sections


def _make_chunk(doc: ParsedDocument, path: list[str], blocks: list[Block]) -> Chunk:
    content = [b for b in blocks if b.kind != "heading"]
    kinds = {b.kind for b in content}
    kind: Literal["text", "table", "mixed"] = (
        "mixed" if len(kinds) > 1 else ("table" if kinds == {"table"} else "text")
    )
    text = "\n\n".join(b.text for b in blocks)
    page_start = min(b.page for b in blocks)
    digest = hashlib.sha256(f"{doc.doc_id}|{page_start}|{text}".encode()).hexdigest()[:16]
    return Chunk(
        chunk_id=f"{doc.doc_id}:{digest}",
        doc_id=doc.doc_id,
        doc_title=doc.title,
        section_path=path,
        page_start=page_start,
        page_end=max(b.page for b in blocks),
        kind=kind,
        text=text,
        token_estimate=estimate_tokens(text),
        chunker=CHUNKER_NAME,
    )


def _common_prefix(a: list[str], b: list[str]) -> list[str]:
    prefix: list[str] = []
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        prefix.append(x)
    return prefix


def merge_small_chunks(
    doc: ParsedDocument, chunks: list[Chunk], config: ChunkerConfig
) -> list[Chunk]:
    """Merge a chunk under min_tokens into its next sibling when both share a parent."""
    merged: list[Chunk] = []
    for chunk in chunks:
        if merged:
            prev = merged[-1]
            small = min(prev.token_estimate, chunk.token_estimate) < config.min_tokens
            siblings = prev.section_path[:-1] == chunk.section_path[:-1]
            fits = prev.token_estimate + chunk.token_estimate <= config.max_tokens
            if small and siblings and fits:
                path = _common_prefix(prev.section_path, chunk.section_path)
                blocks = [
                    Block(
                        prev.kind if prev.kind != "mixed" else "text", prev.text, prev.page_start
                    ),
                    Block(
                        chunk.kind if chunk.kind != "mixed" else "text", chunk.text, chunk.page_end
                    ),
                ]
                merged[-1] = _make_chunk(doc, path, blocks)
                continue
        merged.append(chunk)
    return merged


def chunk_document(doc: ParsedDocument, config: ChunkerConfig | None = None) -> list[Chunk]:
    """Split a parsed document into chunks, following the rules in the module docstring."""
    config = config or ChunkerConfig()
    tracker = SectionTracker(doc.toc)
    chunks: list[Chunk] = []
    buffer: list[Block] = []
    buffer_path: list[str] = []

    def flush(*, keep_overlap: bool) -> None:
        nonlocal buffer
        has_content = any(b.kind != "heading" for b in buffer)
        if has_content and not _is_excluded(buffer_path, config):
            chunks.append(_make_chunk(doc, buffer_path, buffer))
        buffer = _overlap_tail(buffer, config.overlap_tokens) if keep_overlap else []

    def buffer_tokens() -> int:
        return sum(estimate_tokens(b.text) for b in buffer)

    for page in doc.pages:
        tracker.start_page(page.page)
        for block in split_blocks(page.markdown, page.page):
            if block.kind == "heading":
                new_path = tracker.on_heading(block)
                if new_path != buffer_path:
                    flush(keep_overlap=False)
                    buffer_path = new_path
                buffer.append(block)
                continue
            if tracker.path != buffer_path:
                flush(keep_overlap=False)
                buffer_path = tracker.path
            for piece in split_oversized(block, config.max_tokens):
                over = buffer_tokens() + estimate_tokens(piece.text) > config.max_tokens
                if over and any(b.kind != "heading" for b in buffer):
                    flush(keep_overlap=True)
                buffer.append(piece)
        tracker.end_page()
    flush(keep_overlap=False)
    return merge_small_chunks(doc, chunks, config)
