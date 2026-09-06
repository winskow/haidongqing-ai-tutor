import json

import pytest

from scripts.import_shaanxi_admissions import MANIFEST_PATH, parse_data_row


def test_shaanxi_manifest_pins_two_official_html_tables():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "SN"
    assert [(item["admission_year"], item["track"]) for item in documents] == [(2024, "文史"), (2024, "理工")]
    assert [item["expected_row_count"] for item in documents] == [323, 547]
    assert sum(item["expected_row_count"] for item in documents) == 870
    assert all(item["page_url"].startswith("https://www.sneac.com/") for item in documents)
    assert all(item["download_url"].startswith("https://www.sneac.com/") for item in documents)


def test_shaanxi_row_preserves_counts_score_and_rank():
    row = parse_data_row(["1", "文史", "1001", "北京大学", "21", "21", "643", "26"], "文史")
    assert row["source_row"] == 2
    assert row["official_sequence"] == 1
    assert row["major_code"] == "W01"
    assert row["major_name"] == "文史·本科一批院校投档"
    assert row["plan_count"] == 21
    assert row["admitted_count"] == 21
    assert row["min_score"] == 643
    assert row["min_rank"] == 26


def test_shaanxi_track_and_numeric_fields_fail_closed():
    with pytest.raises(RuntimeError, match="序号或科类异常"):
        parse_data_row(["1", "理工", "1001", "北京大学", "21", "21", "643", "26"], "文史")
    with pytest.raises(RuntimeError, match="数值越界"):
        parse_data_row(["1", "文史", "1001", "北京大学", "21", "", "643", "26"], "文史")
    no_filing = parse_data_row(["236", "文史", "9243", "廊坊师范学院", "3", "0", "-", "-"], "文史")
    assert no_filing["min_score_text"] == "无投档考生"
    assert no_filing["min_rank_text"] == "无投档考生"
