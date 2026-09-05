import json

import pytest

from scripts.import_guizhou_admissions import MANIFEST_PATH, parse_data_row


HEADERS_2025 = ["序号", "院校代码", "院校名称", "专业代码", "专业名称", "招考类型", "计划数", "投档人数", "投档最低分", "投档最低位次"]


def test_guizhou_manifest_pins_six_official_sources():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "GZ"
    assert [(document["admission_year"], document["track"]) for document in documents] == [
        (2024, "历史类"), (2024, "物理类"), (2025, "历史类"),
        (2025, "物理类"), (2026, "历史类"), (2026, "物理类"),
    ]
    assert [document["expected_row_count"] for document in documents] == [6528, 18150, 6318, 18325, 6155, 18973]
    assert sum(document["expected_row_count"] for document in documents) == 74449
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://zsksy.guizhou.gov.cn/") for document in documents)


def test_guizhou_row_preserves_major_type_counts_score_and_rank():
    row = parse_data_row(
        ["7", "0007", "安徽财经大学", "101", "金融学类", "一般统考生", "2", "2", "578", "4353"],
        HEADERS_2025,
        "历史类",
    )
    assert row["source_row"] == 8
    assert row["official_sequence"] == 7
    assert row["major_code"] == "101"
    assert row["major_name"] == "历史类·金融学类（一般统考生）"
    assert row["plan_count"] == 2
    assert row["admitted_count"] == 2
    assert row["min_score"] == 578
    assert row["min_rank"] == 4353
    assert row["tie_breaker"] == "招考类型：一般统考生"


def test_guizhou_empty_filing_and_partial_empty_fields_fail_closed():
    row = parse_data_row(
        ["1", "0001", "阿坝师范学院", "101", "汉语言文学", "一般统考生", "1", "", "", ""],
        HEADERS_2025,
        "历史类",
    )
    assert row["min_score"] is None
    assert row["min_score_text"] == "无投档考生"
    assert row["min_rank_text"] == "无投档考生"
    zero_filing = parse_data_row(
        ["2", "0001", "阿坝师范学院", "102", "英语", "一般统考生", "1", "0", "", ""],
        HEADERS_2025,
        "历史类",
    )
    assert zero_filing["admitted_count"] == 0
    with pytest.raises(RuntimeError, match="空投档字段不一致"):
        parse_data_row(
            ["3", "0001", "阿坝师范学院", "103", "学前教育", "一般统考生", "1", "2", "", ""],
            HEADERS_2025,
            "历史类",
        )
