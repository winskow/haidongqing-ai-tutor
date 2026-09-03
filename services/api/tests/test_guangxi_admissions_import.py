import json

from scripts.import_guangxi_admissions import MANIFEST_PATH, parse_data_row, parse_page


def test_guangxi_manifest_pins_six_official_pages():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "GX"
    assert [document["admission_year"] for document in documents] == [2024, 2024, 2025, 2025, 2026, 2026]
    assert [document["expected_row_count"] for document in documents] == [1561, 3128, 1627, 3498, 1829, 4222]
    assert sum(document["expected_row_count"] for document in documents) == 15865
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://www.gxeea.cn/") for document in documents)
    assert all(document["download_url"] == document["page_url"] for document in documents)


def test_guangxi_regular_group_keeps_track_score_and_remark():
    row = parse_data_row(["10001", "北京大学", "102", "685", "英语成绩要求"], 3, "首选物理")
    assert row["university_name"] == "北京大学"
    assert row["major_name"] == "普通类(首选物理)·专业组 102"
    assert row["min_score"] == 685
    assert row["min_rank"] is None
    assert row["tie_breaker"] == "备注：英语成绩要求"


def test_guangxi_blank_filing_score_is_not_misrepresented_as_zero():
    row = parse_data_row(["12345", "示例大学", "101", "", ""], 4, "首选历史")
    assert row["min_score"] is None
    assert row["min_score_text"] == "无出档考生"
    assert row["tie_breaker"] is None


def test_guangxi_html_parser_requires_title_headers_and_row_count():
    document = {
        "filename": "sample.html",
        "file_type": "html_gbk",
        "title": "2026年本科普通批院校专业组投档最低分数线（首选历史科目组）",
        "track": "首选历史",
        "expected_headers": ["院校代码", "院校名称", "专业组", "投档最低分", "备注"],
        "expected_row_count": 1,
    }
    page = """<!doctype html><html><head><title>2026年本科普通批院校专业组投档最低分数线（首选历史科目组）</title></head>
    <body><table><tr><td colspan=\"5\">说明：表中空白处表示无出档考生。</td></tr>
    <tr><td>院校代码</td><td>院校名称</td><td>专业组</td><td>投档最低分</td><td>备注</td></tr>
    <tr><td>10001</td><td>北京大学</td><td>101</td><td>666</td><td><br></td></tr></table></body></html>"""
    rows = parse_page(page.encode("gbk"), document)
    assert len(rows) == 1
    assert rows[0]["source_row"] == 3
    assert rows[0]["min_score"] == 666
