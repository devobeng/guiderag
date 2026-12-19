import pytest

from guiderag.ingest.chunk import (
    Block,
    ChunkerConfig,
    chunk_document,
    estimate_tokens,
    split_blocks,
    split_oversized,
)
from guiderag.ingest.models import TocEntry
from tests.unit.ingest.conftest import make_doc

TABLE = "| Drug | Dose |\n|---|---|\n| Artesunate | 2.4 mg/kg |\n| Quinine | 20 mg/kg |"


def toc(*entries: tuple[int, str, int, list[str]]) -> list[TocEntry]:
    return [TocEntry(level=lv, title=t, page=p, path=path) for lv, t, p, path in entries]


def test_split_blocks_keeps_tables_whole_and_separates_headings() -> None:
    md = f"# Treatment\n\nIntro line one\nline two\n\n{TABLE}\n\nAfter table."
    blocks = split_blocks(md, page=3)
    assert [b.kind for b in blocks] == ["heading", "text", "table", "text"]
    assert blocks[1].text == "Intro line one\nline two"
    assert blocks[2].text == TABLE
    assert all(b.page == 3 for b in blocks)


def test_chunks_follow_outline_and_never_cross_sections() -> None:
    doc = make_doc(
        ["# 1 Introduction\n\nIntro text about malaria.\n\n# 2 Treatment\n\nGive ACT for 3 days."],
        toc((1, "1 Introduction", 1, ["1 Introduction"]), (1, "2 Treatment", 1, ["2 Treatment"])),
    )
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert [c.section_path for c in chunks] == [["1 Introduction"], ["2 Treatment"]]
    assert "Give ACT" in chunks[1].text
    assert "Intro text" not in chunks[1].text


def test_heading_not_in_outline_becomes_a_subsection() -> None:
    doc = make_doc(
        ["# 3 Recommendations\n\nOverview.\n\n### Evidence and rationale\n\nThree PICO questions."],
        toc((1, "3 Recommendations", 1, ["3 Recommendations"])),
    )
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert chunks[-1].section_path == ["3 Recommendations", "Evidence and rationale"]


def test_outline_entry_without_visible_heading_applies_from_next_page() -> None:
    doc = make_doc(
        ["# 1 Intro\n\nPage one text.", "Page two text."],
        toc((1, "1 Intro", 1, ["1 Intro"]), (1, "2 Hidden", 1, ["2 Hidden"])),
    )
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert [(c.section_path, c.page_start) for c in chunks] == [(["1 Intro"], 1), (["2 Hidden"], 2)]


def test_without_outline_markdown_heading_levels_build_the_path() -> None:
    doc = make_doc(["# Part A\n\nText A.\n\n## Detail\n\nText B.\n\n# Part B\n\nText C."])
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert [c.section_path for c in chunks] == [["Part A"], ["Part A", "Detail"], ["Part B"]]


def test_long_sections_are_split_with_overlap() -> None:
    sentences = " ".join(f"Sentence number {i} about dosing." for i in range(200))
    doc = make_doc([f"# 1 Dosing\n\n{sentences}"], toc((1, "1 Dosing", 1, ["1 Dosing"])))
    config = ChunkerConfig(max_tokens=200, overlap_tokens=30)
    chunks = chunk_document(doc, config)
    assert len(chunks) > 3
    assert all(c.token_estimate <= config.max_tokens + config.overlap_tokens for c in chunks)
    last_sentence_of_first = chunks[0].text.split(". ")[-1]
    assert last_sentence_of_first in chunks[1].text


def test_oversized_table_is_split_by_rows_and_repeats_header() -> None:
    rows = "\n".join(f"| Drug {i} | {i} mg |" for i in range(100))
    table = Block("table", f"| Drug | Dose |\n|---|---|\n{rows}", page=5)
    parts = split_oversized(table, max_tokens=100)
    assert len(parts) > 1
    for part in parts:
        assert part.text.startswith("| Drug | Dose |\n|---|---|")
        assert estimate_tokens(part.text) <= 100
    all_rows = [line for p in parts for line in p.text.splitlines()[2:]]
    assert len(all_rows) == 100


def test_table_chunks_are_labelled() -> None:
    doc = make_doc([f"# 5 Doses\n\n{TABLE}"], toc((1, "5 Doses", 1, ["5 Doses"])))
    (chunk,) = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert chunk.kind == "table"
    assert "| Artesunate | 2.4 mg/kg |" in chunk.text


def test_noise_sections_are_excluded() -> None:
    doc = make_doc(
        [
            "# 1. Abbreviations\n\nACT: artemisinin combination therapy",
            "# 2. Treatment\n\nUse ACT.",
        ],
        toc(
            (1, "1. Abbreviations", 1, ["1. Abbreviations"]),
            (1, "2. Treatment", 2, ["2. Treatment"]),
        ),
    )
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert [c.section_path for c in chunks] == [["2. Treatment"]]


def test_small_sibling_chunks_are_merged() -> None:
    doc = make_doc(
        ["# 4 Vector control\n\n## Class A\n\n- drug one\n\n## Class B\n\n- drug two"],
        toc((1, "4 Vector control", 1, ["4 Vector control"])),
    )
    chunks = chunk_document(doc, ChunkerConfig(min_tokens=40))
    assert len(chunks) == 1
    assert chunks[0].section_path == ["4 Vector control"]
    assert "drug one" in chunks[0].text
    assert "drug two" in chunks[0].text


def test_chunk_ids_are_deterministic_and_carry_context() -> None:
    doc = make_doc(["# 2 Treatment\n\nUse ACT."], toc((1, "2 Treatment", 1, ["2 Treatment"])))
    first = chunk_document(doc, ChunkerConfig(min_tokens=0))
    second = chunk_document(doc, ChunkerConfig(min_tokens=0))
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert first[0].chunk_id.startswith("test-doc:")
    assert first[0].contextualized_text.startswith("Test guideline | 2 Treatment | p. 1\n\n")


def test_invalid_overlap_is_rejected() -> None:
    with pytest.raises(ValueError, match="overlap_tokens"):
        ChunkerConfig(max_tokens=100, overlap_tokens=100)
