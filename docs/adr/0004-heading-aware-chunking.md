# 4. Heading-aware chunking (v1)

Date: 2026-12-19

## Status

Accepted. To be measured against alternatives once the eval set exists (Dec 20 to 24).

## Context

Fixed-size chunking (every N tokens) is simple but cuts tables in half and mixes the end of one section with the start of the next, so a retrieved chunk can carry the wrong context.

## Decision

`chunk.py` v1:

- Chunks never cross a section boundary. Every chunk has one `section_path`.
- Tables are never split mid-row; oversized tables split by rows and repeat the header row.
- Text is packed to 500 estimated tokens, with about 60 tokens of sentence overlap between consecutive chunks in the same section.
- Very small sibling chunks are merged; noise sections (references, abbreviations, contents, contributor lists) are dropped.
- Each chunk carries a context header (`document | section path | page`) that is prepended when embedding.
- Chunk ids are a hash of document, page and text, so they are stable across runs but change when the chunker changes.

## Consequences

- First run on the corpus: 1,778 chunks, median 296 tokens, 204 table chunks.
- Because chunk ids change when chunking changes, eval gold labels must reference a document, page and quoted text, not chunk ids. Otherwise every chunking experiment would invalidate the eval set.
- Token counts are estimated (characters / 4) until the embedding model is chosen.
- The 500 / 60 sizes are starting points. The ablation table will compare them with at least one alternative.
