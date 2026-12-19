from pathlib import Path

import pymupdf

from guiderag.ingest.models import Source
from guiderag.ingest.parse import build_toc, clean_markdown, clean_title, parse_pdf


def test_clean_markdown_fixes_glyph_bullets_and_bold_headings() -> None:
    raw = "# **1 Introduction**   \n\n\n\n- [ reduce salt\n- [ stay active\n"
    assert clean_markdown(raw) == "# 1 Introduction\n\n- reduce salt\n- stay active"


def test_clean_markdown_keeps_real_checkbox_text_untouched() -> None:
    assert clean_markdown("- [link](https://x.org)") == "- [link](https://x.org)"


def test_clean_title_collapses_tabs_and_spaces() -> None:
    assert clean_title("2\tMethod for developing the guideline ") == (
        "2 Method for developing the guideline"
    )


def test_build_toc_makes_breadcrumb_paths() -> None:
    toc = build_toc([[1, "4. Prevention", 36], [2, "4.1 Vector control", 36], [1, "5. Cases", 90]])
    assert [e.path for e in toc] == [
        ["4. Prevention"],
        ["4. Prevention", "4.1 Vector control"],
        ["5. Cases"],
    ]


def test_build_toc_repairs_staircase_levels_from_numbering() -> None:
    # Real bug in the WHO hypertension PDF: bookmark levels drift deeper and deeper.
    toc = build_toc(
        [
            [1, "Executive summary", 9],
            [2, "1\tIntroduction", 13],
            [2, "2 Methods", 15],
            [3, "2.1 Contributors", 15],
            [4, "2.2 Framework", 15],
            [5, "2.3 Outcomes", 16],
        ]
    )
    assert toc[1].path == ["1 Introduction"]
    assert toc[4].path == ["2 Methods", "2.2 Framework"]
    assert toc[5].path == ["2 Methods", "2.3 Outcomes"]


def test_build_toc_drops_bookmarks_that_are_not_sections() -> None:
    toc = build_toc(
        [
            [1, "_GoBack", 1],
            [1, "Fig. 2 Framework for analysis", 9],
            [1, "Table 3 Doses", 10],
            [1, "© World Health Organization 2021", 2],
            [1, "Introduction", 0],
            [1, "Methods", 4],
        ]
    )
    assert [e.title for e in toc] == ["Methods"]


def test_parse_pdf_returns_pages_and_outline(tmp_path: Path, source: Source) -> None:
    pdf = tmp_path / "doc.pdf"
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for title, body in [("1 Introduction", "Malaria is a disease."), ("2 Treatment", "Use ACT.")]:
        page = doc.new_page()
        page.insert_text((72, 72), title, fontsize=20)
        page.insert_text((72, 110), body, fontsize=11)
    doc.set_toc([[1, "1 Introduction", 1], [1, "2 Treatment", 2]])
    doc.save(pdf)
    doc.close()

    parsed = parse_pdf(pdf, source)

    assert parsed.page_count == 2
    assert [p.page for p in parsed.pages] == [1, 2]
    assert "Malaria is a disease." in parsed.pages[0].markdown
    assert "Use ACT." in parsed.pages[1].markdown
    assert [e.path for e in parsed.toc] == [["1 Introduction"], ["2 Treatment"]]
