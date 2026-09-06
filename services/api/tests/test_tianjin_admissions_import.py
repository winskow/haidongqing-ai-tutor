import json

import pytest

from scripts.import_tianjin_admissions import MANIFEST_PATH, parse_data_row


def test_tianjin_manifest_pins_verified_official_content_mirror():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    document = manifest["documents"][0]
    assert manifest["province_code"] == "TJ"
    assert document["admission_year"] == 2024
    assert document["batch"] == "普通类本科批次A阶段"
    assert document["expected_page_count"] == 61
    assert document["expected_sequence_count"] == 1809
    assert document["expected_row_count"] == 1807
    assert document["expected_excluded_empty_count"] == 2
    assert document["expected_withdrawn_note_count"] == 9
    assert len(document["expected_sha256"]) == 64
    assert document["page_url"].startswith("https://gaokao.chsi.com.cn/")


def test_tianjin_row_preserves_group_score_and_tie_breaker():
    row = parse_data_row(["1", "000201", "安徽财经大学", "582", "107", "110", "92"], 3)
    assert row is not None
    assert row["official_sequence"] == 1
    assert row["university_code"] == "0002"
    assert row["major_code"] == "01"
    assert row["major_name"] == "综合改革·安徽财经大学01专业组"
    assert row["min_score"] == 582
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "语文107；数学110；外语92"


def test_tianjin_high_score_text_and_empty_filing_fail_closed():
    high = parse_data_row(["52", "005602", "北京大学", "674分及以上", "119", "134", "141"], 54)
    assert high is not None
    assert high["min_score"] is None
    assert high["min_score_text"] == "674分及以上"
    assert parse_data_row(["329", "029304", "甘肃政法大学", "/", "/", "/", "/"], 331) is None
    with pytest.raises(RuntimeError, match="空投档标记不完整"):
        parse_data_row(["329", "029304", "甘肃政法大学", "/", "/", "80", "/"], 331)
    with pytest.raises(RuntimeError, match="同分项异常"):
        parse_data_row(["1", "000201", "安徽财经大学", "582", "107", "", "92"], 3)
