import json

import pytest

from scripts.import_hebei_admissions import MANIFEST_PATH, expected_headers, parse_data_row


def test_hebei_manifest_pins_six_official_workbooks():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HB"
    assert [document["admission_year"] for document in documents] == [2024, 2024, 2025, 2025, 2026, 2026]
    assert [document["expected_row_count"] for document in documents] == [6639, 18281, 6677, 19474, 6802, 21042]
    assert sum(document["expected_row_count"] for document in documents) == 78915
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://www.hebeea.edu.cn/") for document in documents)
    assert all(document["download_url"].startswith("https://file.hebeea.edu.cn/") for document in documents)


def test_hebei_headers_follow_official_year_wording():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    headers_2024 = expected_headers(manifest["documents"][0])
    headers_2026 = expected_headers(manifest["documents"][4])
    assert headers_2024[5] == "语数成绩"
    assert headers_2026[5] == "语数成绩之和"
    assert headers_2026[-1] == "备注"


def test_hebei_regular_row_keeps_score_tie_breaker_and_remark_without_rank():
    row = parse_data_row(
        ["0118", "北京理工大学[公办]", "06", "工科试验班(未来精工技术)", 678, 255, 129, 141, 90, 98, 94, 23, "珠海校区"],
        864,
    )
    assert row["university_name"] == "北京理工大学[公办]"
    assert row["major_name"] == "工科试验班(未来精工技术)"
    assert row["min_score"] == 678
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("语数255；语数最高129")
    assert row["tie_breaker"].endswith("备注：珠海校区")


def test_hebei_blank_filing_score_preserves_official_no_source_meaning():
    row = parse_data_row(
        ["0556", "海南比勒费尔德应用科学大学[中外合作办学]", "06", "软件工程", None, None, None, None, None, None, None, None, None],
        3799,
    )
    assert row["min_score"] is None
    assert row["min_score_text"] == "控制线上无合格生源"
    assert row["tie_breaker"] is None


def test_hebei_partial_tie_breaker_fails_closed():
    with pytest.raises(RuntimeError, match="同分排序项不完整"):
        parse_data_row(
            ["0005", "安徽财经大学[公办]", "01", "经济学", 593, 222, None, 125, 81, 94, 71, 35, None],
            6,
        )
