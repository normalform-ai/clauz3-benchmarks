"""Evidence manifest, archive exclusions and model backfill."""

import json
import tarfile
from pathlib import Path

from clauz3_benchmarks.provenance import archive, backfill_models, manifest


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "runs"
    task = root / "local-s0" / "clauz3" / "copy-file"
    (task / "clauz3-home").mkdir(parents=True)
    (task / "clauz3-home" / "approval-history.sqlite").write_bytes(b"store")
    (task / "coder-0.jsonl").write_text(
        json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-5-5"}})
        + "\n"
        + json.dumps({"type": "result", "modelUsage": {"claude-sonnet-5-5": {}}})
        + "\n"
    )
    (task / "report.json").write_text(json.dumps({"task": "copy-file"}))
    (root / "local-s0" / "spend.json").write_text(json.dumps({"spent_usd": 0}))
    return root


def test_backfill_adds_resolved_models_once(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    assert backfill_models(root) == 1
    report = json.loads((root / "local-s0/clauz3/copy-file/report.json").read_text())
    assert report["resolved_models"] == {
        "main": "claude-sonnet-5-5",
        "billed": ["claude-sonnet-5-5"],
    }
    assert report["resolved_models_source"].startswith("backfilled")
    assert backfill_models(root) == 0


def test_manifest_hashes_everything_and_archive_skips_approval_store(
    tmp_path: Path,
) -> None:
    root = make_root(tmp_path)
    files = manifest(root)["local-s0"]
    store = "local-s0/clauz3/copy-file/clauz3-home/approval-history.sqlite"
    assert files[store]["archived"] is False
    assert len(files["local-s0/spend.json"]["sha256"]) == 64
    out = tmp_path / "evidence.tar.gz"
    archive(root, out, {"local-s0": files})
    names = tarfile.open(out).getnames()
    assert "runs/local-s0/spend.json" in names
    assert not any("clauz3-home" in n for n in names)
