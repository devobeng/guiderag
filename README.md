# GuideRAG

Cited question answering over WHO clinical guidelines. GuideRAG retrieves the passages that answer a clinician's question, answers only from them with inline citations, and says so when the guidelines don't cover the question.

> Portfolio project. Not medical advice.

[![CI](https://github.com/devobeng/guiderag/actions/workflows/ci.yml/badge.svg)](https://github.com/devobeng/guiderag/actions/workflows/ci.yml)

## Status

| Area | State |
| --- | --- |
| Repo, CI, Docker, health checks | Done |
| PDF ingestion and chunking | Done (v1: 2 guidelines, 1,778 chunks) |
| Eval set and runner | Planned |
| Hybrid retrieval and reranking | Planned |
| MCP server and agent | Planned |
| Tracing, deploy | Planned |

Results (Recall@5, faithfulness, citation accuracy, refusal accuracy, p95 latency, cost per query) will be published here as an ablation table as each component lands.

## Architecture

```
Guideline PDFs -> parse and chunk -> embed and index -> Postgres (pgvector + full-text)
                                                              ^
Chat UI <-> Agent (FastAPI, Claude) <-> MCP server <-> hybrid search + rerank
                      |
                      +-> tracing (tokens, cost, latency) and eval runner (CI gate)
```

Design decisions are recorded in [docs/adr](docs/adr).

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Docker.

```bash
cp .env.example .env
make install          # create the virtualenv and install pre-commit hooks
make up               # start Postgres (pgvector) and the API in Docker
curl localhost:8000/readyz
```

Run the API on your machine against the Docker database instead:

```bash
docker compose up -d db
make dev
```

## Ingestion

```bash
make ingest           # download, verify, parse and chunk every source in config/sources.yaml
```

Or step by step with `uv run guiderag ingest download | parse | chunk`. Outputs go to `data/processed/`: one `<id>.parsed.json` per document (per-page markdown plus outline) and a single `chunks.jsonl`.

| Source | Pages | Chunks |
| --- | --- | --- |
| [WHO guidelines for malaria](https://www.who.int/publications/i/item/guidelines-for-malaria), 10 Sep 2026 | 494 | 1,646 |
| [Guideline for the pharmacological treatment of hypertension in adults](https://www.who.int/publications/i/item/9789240033986), 2021 | 61 | 132 |

## Development

| Command | What it does |
| --- | --- |
| `make lint` | Ruff lint and format check |
| `make fmt` | Apply Ruff fixes and formatting |
| `make typecheck` | mypy in strict mode |
| `make test` | Unit tests with coverage (80% minimum) |
| `make test-integration` | Integration tests against the Docker database |
| `make check` | Everything CI runs |

Every pull request runs lint, type check, unit and integration tests, and a Docker build in GitHub Actions.

## Project layout

```
src/guiderag/
  api/          FastAPI app, health and readiness endpoints
  ingest/       PDF parsing and chunking
  retrieval/    BM25, vector search, fusion, reranking
  agent/        LLM loop that calls MCP tools
  mcp_server/   MCP tools over the guideline index
  evals/        Test set, metrics, reports
  config.py     Settings from GUIDERAG_* environment variables
docker/         Database init scripts
docs/adr/       Architecture decision records
tests/          unit/ and integration/
```

## Data

Guideline PDFs are downloaded into `data/raw/` and are not committed. WHO publications are generally licensed CC BY-NC-SA 3.0 IGO; check each document's licence page before use.

## License

MIT, for the code. Guideline documents keep their own licences.
