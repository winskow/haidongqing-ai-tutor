import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.repositories import SQLiteRepository
from scripts.import_regional_score_lines import MANIFEST_PATHS, replace_documents, verify_and_parse


def sample_document() -> tuple[dict[str, object], bytes]:
    payload = "<html><head><title>固定测试样本</title></head><body><p>历史类本科线471分。</p></body></html>".encode()
    document = {
        "id": "sample-ha-lines",
        "admission_year": 2025,
        "title": "固定测试样本",
        "page_url": "https://example.gov.cn/score-lines",
        "expected_sha256": hashlib.sha256(payload).hexdigest(),
        "page_size": len(payload),
        "retrieved_at": "2026-09-07T00:00:00Z",
        "lines": [
            {
                "category": "普通类·历史类",
                "line_type": "ordinary_history_undergraduate",
                "line_name": "历史类本科线",
                "score": 471,
                "evidence": "历史类本科线471分",
            }
        ],
    }
    return document, payload


def test_fixed_sample_validates_hash_title_evidence_and_score():
    document, payload = sample_document()
    assert verify_and_parse(payload, document)[0]["score"] == 471
    with pytest.raises(RuntimeError, match="SHA-256"):
        verify_and_parse(payload + b"changed", document)
    wrong_score = {**document, "lines": [{**document["lines"][0], "score": 472}]}
    with pytest.raises(RuntimeError, match="证据不一致"):
        verify_and_parse(payload, wrong_score)
    unsupported_note = {**document, "lines": [{**document["lines"][0], "note": "页面中不存在的类别说明"}]}
    with pytest.raises(RuntimeError, match="类别说明证据"):
        verify_and_parse(payload, unsupported_note)


def test_repeated_import_is_idempotent_and_failure_rolls_back(tmp_path: Path):
    database = tmp_path / "score-lines.db"
    SQLiteRepository(database)
    document, payload = sample_document()
    manifest = {"province_code": "HA"}
    staged = [(manifest, document, payload, verify_and_parse(payload, document))]
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, staged)
        replace_documents(db, staged)
        assert db.execute(
            "SELECT count(*) FROM admission_score_lines WHERE source_id=?", (document["id"],)
        ).fetchone()[0] == 1
        invalid_lines = [{**staged[0][3][0], "score": -1}]
        with pytest.raises(sqlite3.IntegrityError):
            replace_documents(db, [(manifest, document, payload, invalid_lines)])
        assert db.execute(
            "SELECT score FROM admission_score_lines WHERE source_id=?", (document["id"],)
        ).fetchone()[0] == 471


def test_manifests_cover_four_regions_with_thirty_ordinary_lines():
    manifests = [json.loads(path.read_text(encoding="utf-8")) for path in MANIFEST_PATHS]
    assert [manifest["province_code"] for manifest in manifests] == ["HA", "JL", "SC", "XZ"]
    assert sum(len(document["lines"]) for manifest in manifests for document in manifest["documents"]) == 30
