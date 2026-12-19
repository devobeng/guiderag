"""Load and validate the corpus manifest."""

from pathlib import Path

import yaml
from pydantic import BaseModel

from guiderag.ingest.models import Source


class Manifest(BaseModel):
    sources: list[Source]


def load_manifest(path: Path) -> list[Source]:
    """Read the YAML manifest and reject duplicate ids."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = Manifest.model_validate(data).sources
    ids = [s.id for s in sources]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        msg = f"duplicate source ids in {path}: {', '.join(duplicates)}"
        raise ValueError(msg)
    return sources
