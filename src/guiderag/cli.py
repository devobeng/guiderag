"""Command-line entry point: `guiderag ingest ...`."""

import json
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer

from guiderag.config import get_settings
from guiderag.ingest.chunk import ChunkerConfig, chunk_document
from guiderag.ingest.download import build_client, download_with_retries
from guiderag.ingest.models import ParsedDocument
from guiderag.ingest.parse import parse_pdf
from guiderag.ingest.sources import load_manifest
from guiderag.logging import configure_logging

app = typer.Typer(no_args_is_help=True, help="GuideRAG command-line tools.")
ingest_app = typer.Typer(no_args_is_help=True, help="Download, parse and chunk guidelines.")
app.add_typer(ingest_app, name="ingest")

Manifest = Annotated[Path, typer.Option(help="Corpus manifest.")]
RawDir = Annotated[Path, typer.Option(help="Where PDFs are stored.")]
OutDir = Annotated[Path, typer.Option(help="Where parsed docs and chunks are written.")]
Only = Annotated[list[str] | None, typer.Option(help="Only these source ids.")]

DEFAULT_MANIFEST = Path("config/sources.yaml")
DEFAULT_RAW = Path("data/raw")
DEFAULT_OUT = Path("data/processed")


@app.callback()
def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)


@ingest_app.command()
def download(
    manifest: Manifest = DEFAULT_MANIFEST,
    raw_dir: RawDir = DEFAULT_RAW,
    only: Only = None,
    force: Annotated[bool, typer.Option(help="Re-download even if cached.")] = False,
) -> None:
    """Download PDFs listed in the manifest and verify their checksums."""
    sources = [s for s in load_manifest(manifest) if not only or s.id in only]
    with build_client() as client:
        for source in sources:
            result = download_with_retries(source, raw_dir, client, force=force)
            typer.echo(f"{result.status:<10} {result.source_id}  sha256={result.sha256}")


@ingest_app.command()
def parse(
    manifest: Manifest = DEFAULT_MANIFEST,
    raw_dir: RawDir = DEFAULT_RAW,
    out_dir: OutDir = DEFAULT_OUT,
    only: Only = None,
) -> None:
    """Convert each downloaded PDF to per-page markdown plus its outline."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for source in load_manifest(manifest):
        if only and source.id not in only:
            continue
        doc = parse_pdf(raw_dir / f"{source.id}.pdf", source)
        target = out_dir / f"{source.id}.parsed.json"
        target.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        typer.echo(f"parsed     {source.id}  pages={doc.page_count} toc={len(doc.toc)}")


@ingest_app.command()
def chunk(
    out_dir: OutDir = DEFAULT_OUT,
    max_tokens: Annotated[int, typer.Option(help="Target chunk size.")] = 500,
    overlap_tokens: Annotated[int, typer.Option(help="Overlap between chunks.")] = 60,
) -> None:
    """Chunk every parsed document into one chunks.jsonl file."""
    config = ChunkerConfig(max_tokens=max_tokens, overlap_tokens=overlap_tokens)
    parsed_files = sorted(out_dir.glob("*.parsed.json"))
    if not parsed_files:
        raise typer.BadParameter(f"no parsed documents in {out_dir}; run `ingest parse` first")
    target = out_dir / "chunks.jsonl"
    total: Counter[str] = Counter()
    with target.open("w", encoding="utf-8") as f:
        for path in parsed_files:
            doc = ParsedDocument.model_validate_json(path.read_text(encoding="utf-8"))
            chunks = chunk_document(doc, config)
            for c in chunks:
                f.write(json.dumps(c.model_dump(), ensure_ascii=False) + "\n")
            kinds = Counter(c.kind for c in chunks)
            total.update(kinds)
            sizes = sorted(c.token_estimate for c in chunks)
            median = sizes[len(sizes) // 2] if sizes else 0
            typer.echo(
                f"chunked    {doc.doc_id}  chunks={len(chunks)} median_tokens={median} "
                f"kinds={dict(kinds)}"
            )
    typer.echo(f"wrote {sum(total.values())} chunks to {target}")


@ingest_app.command("all")
def run_all(
    manifest: Manifest = DEFAULT_MANIFEST,
    raw_dir: RawDir = DEFAULT_RAW,
    out_dir: OutDir = DEFAULT_OUT,
) -> None:
    """Download, parse and chunk the whole corpus."""
    download(manifest=manifest, raw_dir=raw_dir, only=None, force=False)
    parse(manifest=manifest, raw_dir=raw_dir, out_dir=out_dir, only=None)
    chunk(out_dir=out_dir, max_tokens=500, overlap_tokens=60)
