import hashlib
import json
from pathlib import Path

import pytest
from scripts import fetch_fixtures as fetch


def make_tree(payload: bytes) -> dict:
    reverse = {v: k for k, v in fetch.QUARANTINE.items()}
    return {"sha": fetch.TREE, "truncated": False, "tree": [
        {"type": "blob", "mode": "100644", "path": reverse.get(p, f"fixtures/{p}"),
         "size": len(payload), "sha": fetch.git_blob_sha(payload)}
        for p in sorted(fetch.required_paths())
    ]}


def test_verified_import(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = b'{"synthetic": true}\n'
    tree = make_tree(data)

    def fake_download(url: str, max_bytes: int) -> bytes:
        return json.dumps(tree).encode() if "/git/trees/" in url else data

    monkeypatch.setattr(fetch, "download", fake_download)
    out = tmp_path / "fixtures"
    assert fetch.import_fixtures(out) == 39
    assert (out / "advanced/scenario-Q.json").read_bytes() == data
    assert (out / "agentic/llm-faults.json").read_bytes() == data
    assert hashlib.sha256(data).hexdigest() in (out / "PROVENANCE.md").read_text()
    with pytest.raises(FileExistsError):
        fetch.import_fixtures(out)


def test_missing_required() -> None:
    tree = make_tree(b"{}")
    tree["tree"].pop()
    with pytest.raises(ValueError, match="Missing required"):
        fetch.inventory(tree)


def test_corruption_leaves_no_partial_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = make_tree(b"{}")

    def fake_download(url: str, max_bytes: int) -> bytes:
        return json.dumps(tree).encode() if "/git/trees/" in url else b"[]"

    monkeypatch.setattr(fetch, "download", fake_download)
    out = tmp_path / "fixtures"
    with pytest.raises(ValueError, match="digest mismatch"):
        fetch.import_fixtures(out)
    assert not out.exists()


@pytest.mark.parametrize("value", ["../escape", "/absolute", "a/../b", "a\\b"])
def test_reject_paths(value: str) -> None:
    with pytest.raises(ValueError):
        fetch.safe_path(value)
