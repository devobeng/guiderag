.PHONY: install dev up down lint fmt typecheck test test-integration check ingest

install:
	uv sync
	uv run pre-commit install

dev:
	uv run uvicorn guiderag.api.app:create_app --factory --reload

up:
	docker compose up -d --build

down:
	docker compose down

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest -m "not integration"

test-integration:
	GUIDERAG_DATABASE_URL=postgresql://guiderag:guiderag@localhost:5432/guiderag \
		uv run pytest -m integration --no-cov

check: lint typecheck test

ingest:
	uv run guiderag ingest all
