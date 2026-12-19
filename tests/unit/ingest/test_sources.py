from pathlib import Path

import pytest

from guiderag.ingest.sources import load_manifest

REPO_MANIFEST = Path(__file__).parents[3] / "config" / "sources.yaml"


def test_repo_manifest_is_valid_and_pinned() -> None:
    sources = load_manifest(REPO_MANIFEST)
    assert sources
    assert all(s.sha256 for s in sources), "every committed source must pin a checksum"


def test_duplicate_ids_are_rejected(manifest_path: Path) -> None:
    text = manifest_path.read_text(encoding="utf-8")
    entry = text.split("sources:\n", 1)[1]
    manifest_path.write_text(text + entry, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate source ids"):
        load_manifest(manifest_path)
