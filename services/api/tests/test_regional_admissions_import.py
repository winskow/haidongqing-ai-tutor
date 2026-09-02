import json
import sqlite3
from pathlib import Path

from app.repositories import SQLiteRepository
from scripts.import_beijing_admissions import MANIFEST_PATH as BEIJING_MANIFEST
from scripts.import_beijing_admissions import parse_html
from scripts.import_official_history_common import replace_documents
from scripts.import_shandong_admissions import MANIFEST_PATH as SHANDONG_MANIFEST
from scripts.import_shandong_admissions import parse_row as parse_shandong_row
from scripts.import_shanghai_admissions import MANIFEST_PATH as SHANGHAI_MANIFEST
from scripts.import_shanghai_admissions import parse_data_row as parse_shanghai_row


def test_three_manifests_pin_three_official_years_hashes_and_row_counts():
    expected = {
        "SD": [20300, 21381, 23853],
        "BJ": [1258, 1397, 1597],
        "SH": [1329, 1379, 1593],
    }
    for path in (SHANDONG_MANIFEST, BEIJING_MANIFEST, SHANGHAI_MANIFEST):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        documents = manifest["documents"]
        assert [document["admission_year"] for document in documents] == [2024, 2025, 2026]
        assert [document["expected_row_count"] for document in documents] == expected[manifest["province_code"]]
        assert all(len(document["expected_sha256"]) == 64 for document in documents)
        assert all(document["page_url"].startswith("https://") for document in documents)


def test_shandong_preserves_rank_range_and_2026_subject_requirement():
    row = parse_shandong_row(
        ["01计算机类", "A003清华大学", "物理、化学", "前50名"],
        3,
        True,
    )
    assert row
    assert row["university_name"] == "清华大学"
    assert row["major_name"] == "计算机类（选考要求：物理、化学）"
    assert row["min_rank"] is None
    assert row["min_rank_text"] == "前50名"


def test_beijing_html_and_tie_breaker_are_parsed_without_rank_invention():
    payload = """
    <html><body><table>
      <tr><th>序号</th><th>院校</th><th>专业组</th><th>总分</th><th>语文</th><th>数学</th><th>外语</th><th>三科选考</th><th>其他要求</th></tr>
      <tr><td>1</td><td>1001</td><td>北京大学</td><td>01</td><td>物理＋化学</td><td>688</td><td>120</td><td>140</td><td>138</td><td>290</td><td>外语线:120</td></tr>
    </table></body></html>
    """.encode()
    document = {"filename": "sample.html", "expected_row_count": 1}
    rows = parse_html(payload, document)
    assert len(rows) == 1
    assert rows[0]["major_name"] == "本科普通批01专业组（物理＋化学）"
    assert rows[0]["min_score"] == 688
    assert rows[0]["min_rank"] is None
    assert rows[0]["tie_breaker"].endswith("其他要求：外语线:120")


def test_shanghai_keeps_withheld_score_as_official_text():
    row = parse_shanghai_row(
        ["10101", "复旦大学(01)", "580分及以上", "", "", "", "", "", "", ""],
        2,
    )
    assert row["university_code"] == "101"
    assert row["major_code"] == "01"
    assert row["min_score"] is None
    assert row["min_score_text"] == "580分及以上"
    assert row["tie_breaker"] == "投档线580分及以上"


def test_shared_replacement_is_idempotent_and_persists_source_labels(tmp_path: Path):
    database = tmp_path / "regional.db"
    SQLiteRepository(database)
    manifest = {"province_code": "SD"}
    document = {
        "id": "sd-sample",
        "admission_year": 2026,
        "batch": "普通类常规批第1次志愿",
        "title": "山东官方固定测试表",
        "page_url": "https://www.sdzk.cn/sample-page",
        "download_url": "https://www.sdzk.cn/sample.xls",
    }
    row = parse_shandong_row(["01计算机类", "A003清华大学", "物理、化学", "前50名"], 2, True)
    assert row
    staged = [(document, "a" * 64, 1024, [row])]
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        replace_documents(db, manifest, staged)
        stored = db.execute(
            "SELECT min_rank,min_rank_text FROM admission_historical_results WHERE id='sd-sample-00002'"
        ).fetchone()
    assert stored == (None, "前50名")
