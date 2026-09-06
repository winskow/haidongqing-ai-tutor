import json
import sqlite3
from pathlib import Path

import pytest

from app.repositories import SQLiteRepository
from scripts.import_anhui_admissions import MANIFEST_PATH, parse_data_row, repair_group
from scripts.import_official_history_common import replace_documents


DOCUMENT = {
    "track": "历史类",
    "pdf_track": "历史科目组合",
}


def test_anhui_manifest_pins_two_traceable_2024_sources():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "AH"
    assert [(document["admission_year"], document["track"]) for document in documents] == [
        (2024, "历史类"), (2024, "物理类"),
    ]
    assert [document["expected_row_count"] for document in documents] == [1504, 3016]
    assert sum(document["expected_row_count"] for document in documents) == 4520
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://jyt.ah.gov.cn/") for document in documents)
    assert all(document["download_url"].startswith("https://") for document in documents)
    assert all("镜像" in document["download_note"] for document in documents)


def test_anhui_row_preserves_group_count_score_and_rank():
    row, repairs = parse_data_row(
        ["2200", "清华大学", "历史科目组合", "004专业组(不限)", "5", "673", "19"],
        3,
        DOCUMENT,
    )
    assert repairs == (0, 0, 0)
    assert row["source_row"] == 3
    assert row["university_code"] == "2200"
    assert row["major_code"] == "004"
    assert row["major_name"] == "历史类·004专业组(不限)"
    assert row["admitted_count"] == 5
    assert row["min_score"] == 673
    assert row["min_rank"] == 19


def test_anhui_known_pdf_glyph_repairs_are_explicit_and_fail_closed():
    repaired, glyph_repaired, suffix_repaired = repair_group(
        "005专业组(不限)(非西藏生源定向西藏就"
    )
    assert repaired == "005专业组(不限)(非西藏生源定向西藏就业)"
    assert glyph_repaired is False
    assert suffix_repaired is True
    repaired, glyph_repaired, suffix_repaired = repair_group("003专业业组)(地理)")
    assert repaired == "003专业组(地理)"
    assert glyph_repaired is True
    assert suffix_repaired is False
    with pytest.raises(RuntimeError, match="专业组异常"):
        parse_data_row(
            ["2200", "清华大学", "历史科目组合", "未知组", "5", "673", "19"],
            3,
            DOCUMENT,
        )


def test_anhui_partial_or_out_of_range_filing_fields_fail_closed():
    with pytest.raises(RuntimeError, match="投档人数异常"):
        parse_data_row(
            ["2200", "清华大学", "历史科目组合", "004专业组(不限)", "", "673", "19"],
            3,
            DOCUMENT,
        )
    with pytest.raises(RuntimeError, match="最低分名次异常"):
        parse_data_row(
            ["2200", "清华大学", "历史科目组合", "004专业组(不限)", "5", "673", "0"],
            3,
            DOCUMENT,
        )


def test_anhui_reimport_is_idempotent_and_failed_replacement_rolls_back(tmp_path: Path):
    database = tmp_path / "anhui.db"
    SQLiteRepository(database)
    manifest = {"province_code": "AH"}
    document = {
        "id": "ah-sample",
        "admission_year": 2024,
        "batch": "普通本科批·历史类",
        "title": "安徽官方固定测试表",
        "page_url": "https://jyt.ah.gov.cn/public/7071/40714763.html",
        "download_url": "https://example.com/anhui.pdf",
    }
    row, _ = parse_data_row(
        ["2200", "清华大学", "历史科目组合", "004专业组(不限)", "5", "673", "19"],
        3,
        DOCUMENT,
    )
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
            "SELECT file_sha256,file_size,row_count FROM admission_source_documents WHERE id='ah-sample'"
        ).fetchone()
        results = db.execute(
            "SELECT min_score,min_rank FROM admission_historical_results WHERE source_document_id='ah-sample'"
        ).fetchall()
    assert source == ("a" * 64, 1024, 1)
    assert results == [(673, 19)]
