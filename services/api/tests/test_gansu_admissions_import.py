import json

import pytest

from scripts.import_gansu_admissions import MANIFEST_PATH, parse_data_row


def test_gansu_manifest_pins_two_official_workbooks():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "GS"
    assert [document["admission_year"] for document in documents] == [2024, 2024]
    assert [document["track"] for document in documents] == ["历史类", "物理类"]
    assert [document["expected_row_count"] for document in documents] == [1543, 3028]
    assert sum(document["expected_row_count"] for document in documents) == 4571
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://www.ganseea.cn/") for document in documents)
    assert all(document["download_url"].endswith(".xls") for document in documents)


def test_gansu_regular_row_preserves_group_score_and_complete_tie_breaker():
    row = parse_data_row(
        ["1000", "北京大学", "016", "普通类", 657, 657, 238, 122, 142, 87, 95, 95, 1],
        3,
        "历史类",
    )
    assert row["university_name"] == "北京大学"
    assert row["major_code"] == "016"
    assert row["major_name"] == "历史类·普通类"
    assert row["min_score"] == 657
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "不含政策性照顾加分总分657；语数之和238；语数最高122；外语142；首选科目87；再选最高95；再选次高95；志愿号1"


def test_gansu_policy_points_are_not_misrepresented_as_raw_total():
    row = parse_data_row(
        ["1002", "清华大学", "014", "普通类", 682, 662, 240, 126, 135, 95, 98, 94, 2],
        5,
        "物理类",
    )
    assert row["min_score"] == 682
    assert row["tie_breaker"].startswith("不含政策性照顾加分总分662")


def test_gansu_missing_tie_and_invalid_codes_fail_closed():
    with pytest.raises(RuntimeError, match="同分排序项不完整"):
        parse_data_row(
            ["1000", "北京大学", "016", "普通类", 657, 657, 238, None, 142, 87, 95, 95, 1],
            3,
            "历史类",
        )
    with pytest.raises(RuntimeError, match="院校字段异常"):
        parse_data_row(
            ["10A0", "北京大学", "016", "普通类", 657, 657, 238, 122, 142, 87, 95, 95, 1],
            3,
            "历史类",
        )
