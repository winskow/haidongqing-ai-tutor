import json

import pytest

from scripts.import_chongqing_admissions import MANIFEST_PATH, parse_data_row, parse_tie_breaker


def test_chongqing_manifest_pins_two_official_pdfs():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "CQ"
    assert [(item["admission_year"], item["track"]) for item in documents] == [(2026, "历史类"), (2026, "物理类")]
    assert [item["expected_row_count"] for item in documents] == [4021, 12508]
    assert sum(item["expected_row_count"] for item in documents) == 16529
    assert all(len(item["expected_sha256"]) == 64 for item in documents)
    assert all(item["download_url"].startswith("http://www.cqksy.cn/") for item in documents)


def test_chongqing_row_repairs_pdf_cell_spill_and_preserves_tie_values():
    row = parse_data_row(
        ["1108", "北京科技大学", "526", "大数据管理与应用(大数据与智能决策)6", "18", "2381", "20125", "", "78"],
        7,
        "物理类",
    )
    assert row["source_row"] == 7
    assert row["major_name"] == "物理类·大数据管理与应用(大数据与智能决策)"
    assert row["min_score"] == 618
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "语数之和238；语数最高120；外语125；首选科目78"


def test_chongqing_tie_breaker_recovers_shifted_first_choice_and_fails_closed():
    assert parse_tie_breaker(["3103", "上海交通大学", "507", "电子信息类", "692", "2601", "381451", "00", ""]) == (
        "语数之和260；语数最高138；外语145；首选科目100"
    )
    assert parse_tie_breaker(["6201", "兰州大学", "539", "哲学", "565", "", "", "", ""]) is None
    with pytest.raises(RuntimeError, match="同分排序项异常"):
        parse_tie_breaker(["1101", "北京大学", "117", "文科试验班", "674", "not-a-number", "", "", "84"])
