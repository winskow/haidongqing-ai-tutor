import json

import pytest

from scripts.import_sichuan_admissions import MANIFEST_PATH, parse_row


def test_sichuan_manifest_pins_complete_official_2024_image_set():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    document = manifest["documents"][0]
    assert manifest["province_code"] == "SC"
    assert document["admission_year"] == 2024
    assert document["page_url"].startswith("https://www.sceea.cn/")
    assert document["expected_image_count"] == 33
    assert len(document["expected_image_sha256"]) == 33
    assert sum(document["expected_page_rows"]) == document["expected_row_count"] == 941
    assert len(document["expected_combined_sha256"]) == 64


def test_sichuan_row_preserves_score_tie_breaker_and_official_blank():
    row = parse_row(["0001", "北京大学", "639", "120", "230", "149", ""], 1, "文科")
    assert row["university_code"] == "0001"
    assert row["min_score"] == 639
    assert row["tie_breaker"] == "语文120，文综230，数学149"
    blank = parse_row(["0549", "湖南大学", "529", "", "", "", "边防子女预科"], 2, "文科")
    assert blank["tie_breaker"] == "同分排序项未公布；官方备注：边防子女预科"
    with pytest.raises(RuntimeError, match="同分排序项异常"):
        parse_row(["0001", "北京大学", "639", "", "230", "149", ""], 3, "文科")
