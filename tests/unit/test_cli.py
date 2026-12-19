import json
import re
from pathlib import Path

from typer.testing import CliRunner

from guiderag.cli import app
from guiderag.ingest.models import TocEntry
from tests.unit.ingest.conftest import make_doc

runner = CliRunner()
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def test_chunk_command_writes_jsonl(tmp_path: Path) -> None:
    doc = make_doc(
        ["# 2 Treatment\n\nGive artemether-lumefantrine twice daily for three days."],
        [TocEntry(level=1, title="2 Treatment", page=1, path=["2 Treatment"])],
    )
    (tmp_path / "test-doc.parsed.json").write_text(doc.model_dump_json(), encoding="utf-8")

    result = runner.invoke(app, ["ingest", "chunk", "--out-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    lines = (tmp_path / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["section_path"] == ["2 Treatment"]


def test_chunk_command_explains_missing_input(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ingest", "chunk", "--out-dir", str(tmp_path)])
    assert result.exit_code != 0
    # CI forces coloured output and the error box wraps long paths, so compare plain text.
    plain = ANSI.sub("", result.output).replace("│", "")
    flat = "".join(plain.split())
    assert "run`ingestparse`first" in flat
