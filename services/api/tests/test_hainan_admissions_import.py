import json

import pytest

from scripts.import_hainan_admissions import MANIFEST_PATH, parse_data_row


def test_hainan_manifest_pins_three_official_sources():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HI"
    assert [document["admission_year"] for document in documents] == [2024, 2025, 2026]
    assert [document["expected_row_count"] for document in documents] == [2241, 2391, 2958]
    assert sum(document["expected_row_count"] for document in documents) == 7590
    assert [document["file_type"] for document in documents] == ["html_utf8", "html_utf8", "xls"]
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://ea.hainan.gov.cn/") for document in documents)
    assert all(document["download_url"].startswith("https://ea.hainan.gov.cn/") for document in documents)


def test_hainan_row_splits_official_combined_code_and_preserves_subject_code():
    row = parse_data_row(["000103", "北京大学(03)", 827, "000"], 3)
    assert row["university_code"] == "0001"
    assert row["university_name"] == "北京大学"
    assert row["major_code"] == "03"
    assert row["major_name"] == "北京大学(03)"
    assert row["min_score"] == 827
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "科目要求代码：000"


def test_hainan_group_suffix_score_and_subject_code_fail_closed():
    with pytest.raises(RuntimeError, match="院校专业组名称异常"):
        parse_data_row(["000103", "北京大学(02)", 827, "000"], 3)
    with pytest.raises(RuntimeError, match="投档分异常"):
        parse_data_row(["000103", "北京大学(03)", None, "000"], 3)
    with pytest.raises(RuntimeError, match="科目要求代码异常"):
        parse_data_row(["000103", "北京大学(03)", 827, "44"], 3)
