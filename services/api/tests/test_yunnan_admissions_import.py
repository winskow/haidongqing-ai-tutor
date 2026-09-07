import json
import sqlite3
from pathlib import Path

import pytest

from app.repositories import SQLiteRepository
from scripts.import_official_history_common import replace_documents
from scripts.import_yunnan_admissions import MANIFEST_PATH, parse_data_row


def test_yunnan_manifest_pins_six_traceable_2024_official_reports():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["province_code"] == "YN"
    assert len(manifest["documents"]) == 6
    assert sum(document["expected_row_count"] for document in manifest["documents"]) == 885
    assert sum(sum(document["expected_page_rows"]) for document in manifest["documents"]) == 885
    assert {document["admission_year"] for document in manifest["documents"]} == {2024}
    for document in manifest["documents"]:
        assert len(document["expected_sha256"]) == 64
        assert document["download_url"].startswith("https://www.ynzs.cn/upload/files/")
        assert "云南省招生考试院公开录取日报" in document["source_note"]
        assert document["expected_column_count"] == 6 + len(document["score_stages"])


def test_yunnan_row_removes_watermark_and_preserves_original_score():
    row = parse_data_row(
        ["W\n一本", "W\n文史", "W\n1102", ". Y N Z\n中国人民大学", "S.\n32", "C N\n683", "663"],
        2,
        ["原始志愿最低分"],
    )
    assert row["university_code"] == "1102"
    assert row["university_name"] == "中国人民大学"
    assert row["major_code"] == "WS-YB"
    assert row["major_name"] == "文史类·一本·录取日报"
    assert row["admitted_count"] == 32
    assert row["min_score"] == 663
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "最高录取分：683；原始志愿最低分：663"


def test_yunnan_collection_row_uses_lowest_published_stage_and_keeps_all_rounds():
    row = parse_data_row(
        ["一本", "理工", "5308", "云南师范大学", "2417", "615", "520", "508", "505", ""],
        60,
        ["原始志愿最低分", "第一次征集最低分", "第二次征集最低分", "第三次征集最低分"],
    )
    assert row["major_code"] == "LG-YB"
    assert row["min_score"] == 505
    assert row["min_score_text"] == "505"
    assert row["tie_breaker"] == (
        "最高录取分：615；原始志愿最低分：520；第一次征集最低分：508；第二次征集最低分：505"
    )


def test_yunnan_invalid_or_empty_scores_fail_closed():
    with pytest.raises(RuntimeError, match="未发布任何志愿阶段最低分"):
        parse_data_row(
            ["一本", "理工", "5308", "云南师范大学", "1", "615", "", ""],
            2,
            ["原始志愿最低分", "第一次征集最低分"],
        )
    with pytest.raises(RuntimeError, match="最低分高于最高分"):
        parse_data_row(
            ["一本", "理工", "5308", "云南师范大学", "1", "500", "501"],
            2,
            ["原始志愿最低分"],
        )


def test_yunnan_reimport_is_idempotent_and_failed_replacement_rolls_back(tmp_path: Path):
    database = tmp_path / "yunnan.db"
    SQLiteRepository(database)
    manifest = {"province_code": "YN"}
    document = {
        "id": "yn-sample",
        "admission_year": 2024,
        "batch": "普通高校招生录取日报·7月23日",
        "title": "云南官方固定测试表",
        "page_url": "https://www.ynzs.cn/html/content/5362.html#sample",
        "download_url": "https://example.com/yunnan.pdf",
    }
    row = parse_data_row(
        ["一本", "文史", "1102", "中国人民大学", "32", "683", "663"],
        2,
        ["原始志愿最低分"],
    )
    for key in ("category", "track", "stage_scores"):
        row.pop(key)
    staged = [(document, "a" * 64, 1024, [row])]
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        replace_documents(db, manifest, staged)
        db.commit()

    broken = [(document, "b" * 64, 2048, [row, row])]
    with pytest.raises(sqlite3.IntegrityError):
        with sqlite3.connect(database) as db:
            db.execute("PRAGMA foreign_keys = ON")
            replace_documents(db, manifest, broken)

    with sqlite3.connect(database) as db:
        source = db.execute(
            "SELECT file_sha256,file_size,row_count FROM admission_source_documents WHERE id='yn-sample'"
        ).fetchone()
        results = db.execute(
            "SELECT min_score,min_score_text,min_rank FROM admission_historical_results "
            "WHERE source_document_id='yn-sample'"
        ).fetchall()
    assert source == ("a" * 64, 1024, 1)
    assert results == [(663, "663", None)]
