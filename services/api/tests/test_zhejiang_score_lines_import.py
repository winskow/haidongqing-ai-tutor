import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.repositories import SQLiteRepository
from scripts.import_zhejiang_score_lines import MANIFEST_PATH, replace_documents, verify_and_parse


def sample_document() -> tuple[dict[str, object], bytes]:
    payload = """
    <html><body>
      <table><tr><th>普通类</th><th>第一段</th><th>第二段</th></tr><tr><td>分数线</td><td>494</td><td>266</td></tr></table>
      <p>划定特殊类型招生控制线 594 分，用于强基计划。</p>
    </body></html>
    """.encode()
    document = {
        "id": "sample-score-lines",
        "admission_year": 2026,
        "title": "固定测试样本",
        "page_url": "https://www.zjzs.net/sample",
        "expected_sha256": hashlib.sha256(payload).hexdigest(),
        "page_size": len(payload),
        "retrieved_at": "2026-09-02T00:00:00Z",
        "expected_columns": 3,
        "lines": [
            {"category": "普通类", "line_type": "ordinary_first_section", "line_name": "第一段", "score": 494},
            {"category": "普通类", "line_type": "ordinary_second_section", "line_name": "第二段", "score": 266},
            {"category": "普通类", "line_type": "special_type_control", "line_name": "特殊类型招生控制线", "score": 594},
        ],
    }
    return document, payload


def test_fixed_sample_validates_hash_headers_columns_and_rows():
    document, payload = sample_document()
    rows = verify_and_parse(payload, document)
    assert len(rows) == 3
    assert [row["score"] for row in rows] == [494, 266, 594]
    with pytest.raises(RuntimeError, match="SHA-256"):
        verify_and_parse(payload + b"changed", document)


def test_repeated_import_is_idempotent_and_failure_rolls_back(tmp_path: Path):
    database = tmp_path / "score-lines.db"
    SQLiteRepository(database)
    document, payload = sample_document()
    manifest = {"province_code": "ZJ"}
    staged = [(document, payload, verify_and_parse(payload, document))]
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        replace_documents(db, manifest, staged)
        assert db.execute("SELECT count(*) FROM admission_score_lines WHERE source_id=?", (document["id"],)).fetchone()[0] == 3

        before = db.execute("SELECT score FROM admission_score_lines WHERE id=?", ("sample-score-lines-ordinary_first_section",)).fetchone()[0]
        invalid_lines = [dict(line) for line in staged[0][2]]
        invalid_lines[0]["score"] = -1
        with pytest.raises(sqlite3.IntegrityError):
            replace_documents(db, manifest, [(document, payload, invalid_lines)])
        after = db.execute("SELECT score FROM admission_score_lines WHERE id=?", ("sample-score-lines-ordinary_first_section",)).fetchone()[0]
        assert after == before


def test_manifest_has_three_official_years_and_nine_lines():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert [item["admission_year"] for item in manifest["documents"]] == [2024, 2025, 2026]
    assert sum(len(item["lines"]) for item in manifest["documents"]) == 9
