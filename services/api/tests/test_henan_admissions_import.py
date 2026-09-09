import json

import pytest

from scripts.import_henan_admissions import MANIFEST_PATH, parse_row


def test_henan_manifest_pins_official_2021_arts_and_science_pdfs():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HA"
    assert [(item["admission_year"], item["track"]) for item in documents] == [
        (2021, "文科"), (2021, "理科"),
    ]
    assert [item["expected_row_count"] for item in documents] == [380, 606]
    assert all(len(item["expected_sha256"]) == 64 for item in documents)
    assert all(item["download_url"].startswith("https://www.gaokao.haedu.cn/") for item in documents)


def test_henan_row_preserves_score_and_rejects_partial_score():
    row = parse_row(["0191", "中国社会科学院大学", "633", "137", "139", "00"], 1, "文科")
    assert row["university_code"] == "0191"
    assert row["university_name"] == "中国社会科学院大学"
    assert row["min_score"] == 633
    assert row["major_name"] == "文科"
    empty = parse_row(["1100", "测试大学", "", "", "", ""], 2, "文科")
    assert empty["min_score"] is None
    assert empty["min_score_text"] == "未投档"
    with pytest.raises(RuntimeError, match="投档最低分异常"):
        parse_row(["1100", "测试大学", "", "120", "130", "11"], 3, "文科")


def test_henan_watermark_noise_is_removed_without_guessing_code():
    row = parse_row(["1180%", "Hig!武汉大学(其他单列)", "610", "120", "130", "11"], 1, "理科")
    assert row["university_code"] == "1180"
    assert row["university_name"] == "武汉大学(其他单列)"
    with pytest.raises(RuntimeError, match="院校字段异常"):
        parse_row(["11801234", "测试大学", "610", "120", "130", "11"], 2, "理科")
