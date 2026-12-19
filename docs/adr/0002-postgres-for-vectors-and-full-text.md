# 2. Use Postgres for both vector and full-text search

Date: 2026-12-19

## Status

Accepted

## Context

Hybrid retrieval needs a vector index and a keyword index. A separate vector database and search engine would add two services to run, secure and keep in sync.

## Decision

Store chunks, embeddings (pgvector) and a tsvector full-text index in one Postgres database, and fuse results in application code with reciprocal rank fusion.

## Consequences

- One service to deploy, back up and migrate.
- Postgres full-text ranking is weaker than a dedicated BM25 engine. If evals show this limits Recall@5, revisit with a dedicated keyword index.
- The corpus (10 to 20 guidelines) is far below the scale where pgvector performance is a concern.
