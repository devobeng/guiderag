# Data

Not committed. Recreate it with `make ingest`.

- `raw/<id>.pdf`: source PDFs, downloaded from the URLs in `config/sources.yaml` and verified against their SHA-256.
- `processed/<id>.parsed.json`: per-page markdown and the repaired PDF outline.
- `processed/chunks.jsonl`: one chunk per line, with section path, pages and a stable id.
