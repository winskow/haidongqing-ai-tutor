import io
import json
import zipfile

import openpyxl

from scripts.import_hunan_admissions import (
    MANIFEST_PATH,
    normalize_strict_xlsx,
    official_source_ssl_context,
    parse_data_row,
)


def test_hunan_manifest_pins_three_official_files():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "HN"
    assert [document["admission_year"] for document in documents] == [2024, 2025, 2026]
    assert [document["expected_row_count"] for document in documents] == [5194, 5587, 6624]
    assert sum(document["expected_row_count"] for document in documents) == 17405
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://jyt.hunan.gov.cn/") for document in documents)


def test_hunan_official_source_tls_context_keeps_certificate_verification():
    context = official_source_ssl_context()
    assert context.verify_mode.name == "CERT_REQUIRED"
    assert context.check_hostname is True


def test_hunan_regular_group_keeps_track_score_tie_breaker_and_remark():
    row = parse_data_row(
        ["本科批(普通)", "普通类", "普通类(首选历史)", "1101", "北京大学", "103", "第103组", "660", "245", "125", "141", "86", "94", "94", "1", "英语成绩要求"],
        4,
        False,
    )
    assert row
    assert row["university_name"] == "北京大学"
    assert row["major_name"] == "普通类(首选历史)·第103组"
    assert row["min_score"] == 660
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("语数245")
    assert row["tie_breaker"].endswith("备注：英语成绩要求")


def test_hunan_blank_filing_score_is_not_misrepresented_as_zero():
    row = parse_data_row(
        ["普通类(首选物理)", "8112", "香港珠海学院", "104", "第104组", "", "", "", "", "", "", "", "", "只招收英语语种考生"],
        6627,
        True,
    )
    assert row
    assert row["min_score"] is None
    assert row["min_score_text"] == "线上生源不足"
    assert row["tie_breaker"] == "备注：只招收英语语种考生"


def test_hunan_strict_ooxml_namespace_is_normalized_in_memory():
    source = io.BytesIO()
    workbook = openpyxl.Workbook()
    workbook.active.title = "投档线"
    workbook.save(source)
    strict = io.BytesIO()
    replacements = (
        (b"http://schemas.openxmlformats.org/spreadsheetml/2006/main", b"http://purl.oclc.org/ooxml/spreadsheetml/main"),
        (b"http://schemas.openxmlformats.org/officeDocument/2006/relationships", b"http://purl.oclc.org/ooxml/officeDocument/relationships"),
    )
    with zipfile.ZipFile(io.BytesIO(source.getvalue())) as original, zipfile.ZipFile(strict, "w", zipfile.ZIP_DEFLATED) as target:
        for info in original.infolist():
            content = original.read(info.filename)
            if info.filename.endswith((".xml", ".rels")):
                for transitional, strict_namespace in replacements:
                    content = content.replace(transitional, strict_namespace)
            target.writestr(info, content)
    normalized = normalize_strict_xlsx(strict.getvalue())
    restored = openpyxl.load_workbook(io.BytesIO(normalized), read_only=True)
    assert restored.sheetnames == ["投档线"]
