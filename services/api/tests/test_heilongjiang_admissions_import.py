import json

import pytest

from scripts.import_heilongjiang_admissions import MANIFEST_PATH, parse_data_row


def test_heilongjiang_manifest_pins_six_official_workbooks():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HL"
    assert [document["admission_year"] for document in documents] == [2024, 2024, 2025, 2025, 2026, 2026]
    assert [document["expected_row_count"] for document in documents] == [1289, 2525, 1257, 2790, 1398, 3405]
    assert sum(document["expected_row_count"] for document in documents) == 12664
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://jyt.hlj.gov.cn/") for document in documents)
    assert all(document["download_url"].startswith("https://") for document in documents)


def test_heilongjiang_regular_row_keeps_group_score_and_tie_breaker_without_rank():
    row = parse_data_row(
        ["物理类", "1001", "北京大学", "008", "北京大学物理类第008组(化学)", 692, 263, 136, 139, 96, 98, 96],
        3,
        "物理类",
    )
    assert row["university_name"] == "北京大学"
    assert row["major_code"] == "008"
    assert row["min_score"] == 692
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("语数之和263；语数最高136")


def test_heilongjiang_blank_filing_score_preserves_zero_ties_as_no_score():
    row = parse_data_row(
        ["历史类", "3224", "上海兴伟学院", "001", "上海兴伟学院历史类第001组(不限)", None, 0, 0, 0, 0, 0, 0],
        1400,
        "历史类",
    )
    assert row["min_score"] is None
    assert row["min_score_text"] == "未产生投档分"
    assert row["tie_breaker"] is None


def test_heilongjiang_track_and_partial_tie_breaker_fail_closed():
    with pytest.raises(RuntimeError, match="科类变化"):
        parse_data_row(
            ["历史类", "1001", "北京大学", "008", "北京大学物理类第008组(化学)", 692, 263, 136, 139, 96, 98, 96],
            3,
            "物理类",
        )
    with pytest.raises(RuntimeError, match="同分排序项不完整"):
        parse_data_row(
            ["物理类", "1001", "北京大学", "008", "北京大学物理类第008组(化学)", 692, 263, None, 139, 96, 98, 96],
            3,
            "物理类",
        )
