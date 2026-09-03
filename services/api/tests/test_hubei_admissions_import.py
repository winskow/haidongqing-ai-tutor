import json

from scripts.import_hubei_admissions import MANIFEST_PATH, expected_headers, parse_data_row


def test_hubei_manifest_pins_six_verified_files():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HU"
    assert [document["admission_year"] for document in documents] == [2024, 2024, 2025, 2025, 2026, 2026]
    assert [document["expected_row_count"] for document in documents] == [1384, 2995, 1384, 3176, 1539, 3819]
    assert sum(document["expected_row_count"] for document in documents) == 14297
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith(("https://jyt.hubei.gov.cn/", "https://www.hbksw.com/")) for document in documents)
    assert all(document["download_url"].startswith("https://") for document in documents)


def test_hubei_headers_follow_year_and_track_wording():
    history_2024 = {"track": "首选历史", "expected_score_header": "投档线", "expected_tie_header": "末位投档考生同分排序项"}
    physics_2026 = {"track": "首选物理", "expected_score_header": "投档最低分", "expected_tie_header": "投档最低分同分排序项"}
    assert expected_headers(history_2024)[1][7] == "历史"
    assert expected_headers(physics_2026)[0][3:5] == ["投档最低分", "投档最低分同分排序项"]
    assert expected_headers(physics_2026)[1][7] == "物理"


def test_hubei_regular_group_keeps_track_score_tie_breaker_and_remark():
    row = parse_data_row(
        ["A00105", "北京大学第05组", "化", "691", "260", "134", "145", "96", "97", "93", "1", "国家专项计划"],
        3,
        "首选物理",
    )
    assert row["university_code"] == "A001"
    assert row["university_name"] == "北京大学"
    assert row["major_code"] == "05"
    assert row["major_name"] == "首选物理·北京大学第05组（再选化）"
    assert row["min_score"] == 691
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("语数260")
    assert row["tie_breaker"].endswith("备注：国家专项计划")


def test_hubei_blank_filing_score_is_not_misrepresented_as_zero():
    row = parse_data_row(
        ["C20109", "武汉东湖学院第09组", "不限", "", "", "", "", "", "", "", "", ""],
        100,
        "首选历史",
    )
    assert row["min_score"] is None
    assert row["min_score_text"] == "无出档考生"
    assert row["tie_breaker"] is None
