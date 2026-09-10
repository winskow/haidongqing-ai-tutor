import json
import sqlite3

import pytest

from app.repositories import SQLiteRepository
from scripts.import_henan_admissions import MANIFEST_PATH, load_verified_existing_rows, parse_row


def test_henan_manifest_pins_three_verified_years_of_official_arts_and_science_pdfs():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HA"
    assert [(item["admission_year"], item["track"]) for item in documents] == [
        (2017, "文科"), (2017, "理科"),
        (2018, "文科"), (2018, "理科"),
        (2021, "文科"), (2021, "理科"),
    ]
    assert [item["expected_row_count"] for item in documents] == [294, 415, 327, 470, 380, 606]
    assert [item["expected_unfiled_count"] for item in documents] == [1, 0, 1, 0, 1, 1]
    assert all(len(item["expected_sha256"]) == 64 for item in documents)
    assert all(item["download_url"].startswith("https://www.") for item in documents)


def test_henan_row_preserves_score_and_rejects_partial_score():
    row = parse_row(["0191", "中国社会科学院大学", "633", "137", "139", "00"], 1, "文科", "six_column")
    assert row["university_code"] == "0191"
    assert row["university_name"] == "中国社会科学院大学"
    assert row["min_score"] == 633
    assert row["major_name"] == "文科"
    empty = parse_row(["1100", "测试大学", "", "", "", ""], 2, "文科", "six_column")
    assert empty["min_score"] is None
    assert empty["min_score_text"] == "未投档"
    with pytest.raises(RuntimeError, match="投档最低分异常"):
        parse_row(["1100", "测试大学", "", "120", "130", "11"], 3, "文科", "six_column")


def test_henan_eight_column_row_preserves_counts_and_full_tie_breaker():
    row = parse_row(
        ["0175", "中国科学院大学", "31", "31", "669", "119", "147", "09"],
        1, "理科", "eight_column",
    )
    assert row["plan_count"] == 31
    assert row["admitted_count"] == 31
    assert row["min_score"] == 669
    assert row["tie_breaker"] == "语文 119，数学 147，外语听力 9"


def test_henan_watermark_noise_is_removed_without_guessing_code():
    row = parse_row(["1180%", "Hig!武汉大学(其他单列)", "610", "120", "130", "11"], 1, "理科", "six_column")
    assert row["university_code"] == "1180"
    assert row["university_name"] == "武汉大学(其他单列)"
    with pytest.raises(RuntimeError, match="院校字段异常"):
        parse_row(["11801234", "测试大学", "610", "120", "130", "11"], 2, "理科", "six_column")


def test_henan_existing_rows_are_reused_only_for_exact_hash_and_complete_sequence(tmp_path):
    database = tmp_path / "henan-cache.db"
    SQLiteRepository(database)
    document = {
        "id": "ha-cache-test", "expected_row_count": 2, "expected_unfiled_count": 1,
    }
    digest = "a" * 64
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO admission_source_documents VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (document["id"], "HA", 2018, "本科一批·文科", "测试来源", "https://example.test/page",
             "https://example.test/file.pdf", digest, 100, 2, "2026-09-09T00:00:00+00:00", "official"),
        )
        db.executemany(
            """
            INSERT INTO admission_historical_results(
                id, source_document_id, province_code, admission_year, batch, source_row,
                university_code, university_name, major_code, major_name, plan_count,
                admitted_count, min_score, min_score_text, min_rank, min_rank_text,
                tie_breaker, data_status
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            [
                ("row-1", document["id"], "HA", 2018, "本科一批·文科", 1, "1000", "测试大学", "文科", "文科", 2, 2, 600, None, None, None, "语文 100", "official"),
                ("row-2", document["id"], "HA", 2018, "本科一批·文科", 2, "1001", "测试学院", "文科", "文科", None, None, None, "未投档", None, None, "官方原表未形成投档分", "official"),
            ],
        )
        db.commit()

    rows = load_verified_existing_rows(database, document, digest)
    assert rows is not None
    assert [row["source_row"] for row in rows] == [1, 2]
    assert rows[1]["min_score_text"] == "未投档"
    assert load_verified_existing_rows(database, document, "b" * 64) is None
