import json

import pytest

from scripts.import_xinjiang_admissions import MANIFEST_PATH, parse_data_row, subject_headers


def test_xinjiang_manifest_pins_four_official_pdfs():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "XJ"
    assert [(item["admission_year"], item["track"]) for item in documents] == [
        (2026, "文史"), (2026, "理工"), (2026, "文史"), (2026, "理工"),
    ]
    assert [item["expected_row_count"] for item in documents] == [231, 395, 512, 660]
    assert sum(item["expected_row_count"] for item in documents) == 1798
    assert all(item["page_url"].startswith("https://www.xjzk.gov.cn/") for item in documents)
    assert all(len(item["expected_sha256"]) == 64 for item in documents)


def test_xinjiang_row_preserves_counts_score_and_sorting_components():
    document = {"track": "文史", "major_code": "W01", "batch": "普通类本科一批次·文史"}
    row = parse_data_row(["1001", "北京大学", "17", "17", "658", "630", "132", "235", "117"], 3, document)
    assert row["plan_count"] == 17
    assert row["admitted_count"] == 17
    assert row["min_score"] == 630
    assert row["major_name"] == "文史·普通类本科一批次院校投档"
    assert row["tie_breaker"] == "最高投档分658；最低投档排序：总分630；语文132；综合235；数学117"


def test_xinjiang_zero_filing_and_partial_score_fail_closed():
    document = {"track": "理工", "major_code": "L01", "batch": "普通类本科一批次·理工"}
    row = parse_data_row(["8184", "新疆医科大学", "1", "0", "", "", "", "", ""], 233, document)
    assert row["min_score"] is None
    assert row["min_score_text"] == "无投档考生"
    with pytest.raises(RuntimeError, match="零投档记录仍含分数"):
        parse_data_row(["8184", "新疆医科大学", "1", "0", "400", "", "", "", ""], 233, document)
    with pytest.raises(RuntimeError, match="未知科类"):
        subject_headers("历史类")
