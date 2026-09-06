import json
import sqlite3
from pathlib import Path

import pytest

from app.repositories import SQLiteRepository
from scripts.import_official_history_common import replace_documents
from scripts.import_qinghai_admissions import MANIFEST_PATH, parse_composite_score, parse_data_line


def test_qinghai_manifest_pins_traceable_2024_official_table():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    document = manifest["documents"][0]
    assert manifest["province_code"] == "QH"
    assert document["admission_year"] == 2024
    assert document["batch"] == "本科一段批次H段"
    assert document["expected_page_count"] == 39
    assert sum(document["expected_page_rows"]) == 929
    assert document["expected_track_rows"] == {"文史": 365, "理工": 564}
    assert sum(document["expected_plan_type_rows"].values()) == 929
    assert len(document["expected_sha256"]) == 64
    assert document["download_url"].startswith("https://")
    assert "官方原表" in document["source_note"]


def test_qinghai_row_preserves_track_plan_count_and_composite_scores():
    row = parse_data_line(
        "文史 本科一段 普通班 1002 中国人民大学 4 616.123228129 608.124228123",
        3,
    )
    assert row["university_code"] == "1002"
    assert row["university_name"] == "中国人民大学"
    assert row["major_code"] == "01"
    assert row["major_name"] == "文史类·本科一段H段·普通班"
    assert row["admitted_count"] == 4
    assert row["min_score"] == 608
    assert row["min_score_text"] == "608.124228123"
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "最高投档成绩原值：616.123228129；最低投档成绩原值：608.124228123"


def test_qinghai_special_plan_and_invalid_score_fail_closed():
    row = parse_data_line(
        "理工 本科一段 边防军人子女预科 普通班 5001 重庆大学 1 482.101180102 482.101180102",
        930,
    )
    assert row["major_code"] == "07"
    assert row["major_name"].endswith("边防军人子女预科 普通班")
    with pytest.raises(RuntimeError, match="计划类型异常"):
        parse_data_line(
            "理工 本科一段 未知计划 5001 重庆大学 1 482.101180102 482.101180102",
            930,
        )
    with pytest.raises(RuntimeError, match="格式异常"):
        parse_composite_score("608.12422812", 3, "最低分")


def test_qinghai_inverted_or_empty_filing_fields_fail_closed():
    with pytest.raises(RuntimeError, match="最高分低于最低分"):
        parse_data_line(
            "文史 本科一段 普通班 1002 中国人民大学 4 600.123228129 608.124228123",
            3,
        )
    with pytest.raises(RuntimeError, match="投档人数异常"):
        parse_data_line(
            "文史 本科一段 普通班 1002 中国人民大学 0 616.123228129 608.124228123",
            3,
        )


def test_qinghai_reimport_is_idempotent_and_failed_replacement_rolls_back(tmp_path: Path):
    database = tmp_path / "qinghai.db"
    SQLiteRepository(database)
    manifest = {"province_code": "QH"}
    document = {
        "id": "qh-sample",
        "admission_year": 2024,
        "batch": "本科一段批次H段",
        "title": "青海官方固定测试表",
        "page_url": "https://www.gaokzx.com/gk/zhiyuan/125731.html",
        "download_url": "https://example.com/qinghai.pdf",
    }
    row = parse_data_line(
        "文史 本科一段 普通班 1002 中国人民大学 4 616.123228129 608.124228123",
        3,
    )
    row.pop("track")
    row.pop("plan_type")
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
            "SELECT file_sha256,file_size,row_count FROM admission_source_documents WHERE id='qh-sample'"
        ).fetchone()
        results = db.execute(
            "SELECT min_score,min_score_text,min_rank FROM admission_historical_results "
            "WHERE source_document_id='qh-sample'"
        ).fetchall()
    assert source == ("a" * 64, 1024, 1)
    assert results == [(608, "608.124228123", None)]
