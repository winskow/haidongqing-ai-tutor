import json

import pytest

from scripts.import_shanxi_admissions import MANIFEST_PATH, parse_data_row


def test_shanxi_manifest_pins_four_official_sources():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "SX"
    assert [(document["admission_year"], document["track"]) for document in documents] == [
        (2025, "历史类"), (2025, "物理类"), (2026, "历史类"), (2026, "物理类"),
    ]
    assert [document["expected_row_count"] for document in documents] == [1726, 3462, 1917, 4385]
    assert sum(document["expected_row_count"] for document in documents) == 11490
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("http://www.sxkszx.cn/") for document in documents)
    assert all(document["download_url"].startswith("http://www.sxkszx.cn/") for document in documents)


def test_shanxi_row_preserves_group_and_decimal_tie_breaker():
    row = parse_data_row(["1001", "北京大学", "历史类", "第002组", "664.256136133"], 1, "历史类")
    assert row["university_code"] == "1001"
    assert row["major_code"] == "002"
    assert row["major_name"] == "历史类·第002组"
    assert row["min_score"] == 664
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "语数之和256；语数最高136；外语133"


def test_shanxi_fill_down_empty_score_and_invalid_decimal_fail_closed():
    row = parse_data_row(["", "", "物理类", "第305组", ""], 2, "物理类", "0015", "空军军医大学")
    assert row["university_code"] == "0015"
    assert row["university_name"] == "空军军医大学"
    assert row["min_score"] is None
    assert row["min_score_text"] == "未投档"
    missing_name = parse_data_row(["1693", "", "物理类", "第302组", "628.243127134"], 1141, "物理类")
    assert missing_name["university_name"] == "官方表未列院校名称（代码1693）"
    assert "官方表院校名称为空" in missing_name["tie_breaker"]
    source_typo = parse_data_row(["2349", "烟台大学", "历史类", "第004组(边防军人子女预科", "362.148108029"], 934, "历史类")
    assert source_typo["major_name"] == "历史类·第004组(边防军人子女预科"
    with pytest.raises(RuntimeError, match="最低分格式异常"):
        parse_data_row(["1001", "北京大学", "物理类", "第301组", "686.259132"], 1, "物理类")
    with pytest.raises(RuntimeError, match="专业组异常"):
        parse_data_row(["1001", "北京大学", "物理类", "301组", "686.259132137"], 1, "物理类")
