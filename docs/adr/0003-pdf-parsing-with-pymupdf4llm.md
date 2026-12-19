# 3. Parse PDFs with PyMuPDF4LLM and use the PDF outline for sections

Date: 2026-12-19

## Status

Accepted

## Context

Guideline answers often live in tables (dosing by body weight) and their meaning depends on the section they sit in ("Recommendation" vs "Research gaps"). The parser has to keep tables as tables, keep headings, and report page numbers for citations.

Options considered:

| Option | Tables | Speed (494-page malaria guideline) | Licence |
| --- | --- | --- | --- |
| pypdf | Lost (flattened text) | Fast | BSD |
| PyMuPDF4LLM | Markdown tables | About 100 s | AGPL-3.0 or commercial |
| Docling | Very good, model-based | Slower, downloads ML models | MIT |

## Decision

Use PyMuPDF4LLM, with page headers and footers removed and OCR off (the WHO PDFs are born-digital). Take the section hierarchy from the PDF outline (bookmarks), not from font sizes, and repair the outline where it is wrong (see `build_toc`).

## Consequences

- Tables come out as markdown pipe tables the chunker can keep whole.
- **Licence:** PyMuPDF is AGPL-3.0. Using it in a network service means the service's source must be available to its users. That is fine for this public portfolio project. A company shipping closed-source software would need a commercial licence, or would switch to Docling. The parser sits behind one function, `parse_pdf`, so swapping it is a contained change.
- The ingestion libraries are kept out of the API image (the `ingest` dependency group), so the AGPL code and 450 MB of dependencies are not shipped with the API.
- Outline quality varies by PDF. Inspection found a hidden `_GoBack` bookmark, figure bookmarks, and wrong bookmark levels in the hypertension guideline. Each has a repair and a unit test.
