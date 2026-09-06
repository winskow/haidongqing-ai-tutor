import json

import pytest

from scripts.import_ningxia_admissions import MANIFEST_PATH, parse_data_row, repair_layout_cells


def test_ningxia_manifest_pins_verified_official_content_mirror():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    document = manifest["documents"][0]
    assert manifest["province_code"] == "NX"
    assert document["admission_year"] == 2025
    assert document["batch"] == "普通类本科批B段"
    assert document["expected_page_count"] == 65
    assert document["expected_track_rows"] == {"历史类": 767, "物理类": 1724}
    assert document["expected_row_count"] == 2491
    assert len(document["expected_sha256"]) == 64
    assert document["official_attachment_url"].startswith("https://www.nxjyks.cn/")


def test_ningxia_row_preserves_group_score_track_and_six_ties():
    row = parse_data_row(
        ["1001", "北京大学", "002专业组(选考科目不限)", "637", "236", "119", "131", "82", "96", "92"],
        2,
        "历史类",
    )
    assert row["university_code"] == "1001"
    assert row["major_code"] == "002"
    assert row["major_name"] == "历史类·002专业组(选考科目不限)"
    assert row["min_score"] == 637
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "语数之和236；语数最高119；外语131；首选科目82；再选最高96；再选次高92"


def test_ningxia_special_path_and_pdf_layout_repairs_are_explicit():
    row = parse_data_row(
        ["1210", "天津医科大学", "AA6专业组(选考科目化学和生物)国家专项计", "划531", "205", "106", "112", "51", "77", "76"],
        800,
        "物理类",
    )
    assert row["major_code"] == "AA6"
    assert row["major_name"].endswith("国家专项计划")
    assert row["min_score"] == 531
    assert row["tie_breaker"].endswith("入口类型：国家专项计划")
    repaired = repair_layout_cells(["6513", "中国石油大学(北京)克拉玛", "依502专业组(选考科目化学)", "501", "191", "110", "88", "47", "88", "87"])
    assert repaired[1] == "中国石油大学(北京)克拉玛依"
    assert repaired[2].startswith("502专业组")
    with pytest.raises(RuntimeError, match="总分与单科校验失败"):
        parse_data_row(["1001", "北京大学", "002专业组(选考科目不限)", "600", "236", "119", "131", "82", "96", "92"], 2, "历史类")
