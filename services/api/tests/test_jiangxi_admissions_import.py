import json

from scripts.import_jiangxi_admissions import MANIFEST_PATH, parse_data_row


def test_jiangxi_manifest_pins_three_official_files_and_scope():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "JX"
    assert [document["admission_year"] for document in documents] == [2024, 2025, 2026]
    assert [document["expected_source_row_count"] for document in documents] == [4844, 5249, 615]
    assert [document["expected_row_count"] for document in documents] == [4838, 5243, 609]
    assert sum(document["expected_row_count"] for document in documents) == 10690
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://www.jxeea.cn/") for document in documents)
    assert "缺额院校" in documents[2]["batch"]


def test_jiangxi_regular_group_keeps_track_score_rank_and_remark():
    row = parse_data_row(
        ["1", "历史类", "0003", "中国人民公安大学", "102", "第102组", "606", "1544", "体检要求"],
        9,
    )
    assert row
    assert row["source_row"] == 2
    assert row["university_name"] == "中国人民公安大学"
    assert row["major_name"] == "历史类·第102组"
    assert row["min_score"] == 606
    assert row["min_rank"] == 1544
    assert row["tie_breaker"] == "备注：体检要求"


def test_jiangxi_three_school_student_rows_are_excluded_from_regular_history():
    row = parse_data_row(
        ["4844", "三校生类", "8240", "江西应用科技学院", "901", "第901组", "503", "750", ""],
        9,
    )
    assert row is None
