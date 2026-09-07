import io
import json
import zipfile

import pytest

from scripts.import_fujian_admissions import (
    MANIFEST_PATH,
    extract_verified_pdf,
    parse_ocr_cells,
    score_ocr_consensus,
)


def test_fujian_manifest_pins_two_traceable_2026_official_archives():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["province_code"] == "FJ"
    assert len(manifest["documents"]) == 2
    assert sum(document["expected_row_count"] for document in manifest["documents"]) == 4588
    assert {document["track"] for document in manifest["documents"]} == {"历史科目组", "物理科目组"}
    for document in manifest["documents"]:
        assert sum(document["expected_page_rows"]) == document["expected_row_count"]
        assert len(document["expected_sha256"]) == 64
        assert len(document["expected_pdf_sha256"]) == 64
        assert document["download_url"].startswith("https://www.eeafj.cn/")
        assert "官方ZIP" in document["source_note"]
        assert set(document["expected_ocr_repairs"]) == {
            "code_inherited", "name_inherited", "name_canonicalized", "name_original_fallback",
            "group_code", "track", "batch",
            "code_digit", "name_suffix", "score_digit", "score_conflict",
        }
        assert document["expected_watermark_color_spread"] == 8
        assert document["expected_watermark_min_gray"] == 120
        assert isinstance(document["expected_name_overrides"], dict)


def test_fujian_ocr_row_repairs_code_split_and_preserves_subject_group():
    document = {"track": "历史科目组"}
    row = parse_ocr_cells(
        ["普通类\n本科批", "历史\n科目组", "", "1034福建农林大学", "600 选考生物学", "543", ""],
        2,
        document,
    )
    assert row["university_code"] == "1034"
    assert row["university_name"] == "福建农林大学"
    assert row["major_code"] == "600"
    assert row["major_name"] == "历史类·600 选考生物学"
    assert row["min_score"] == 543
    assert row["min_rank"] is None


def test_fujian_ocr_row_keeps_official_remark_and_repairs_safe_digits():
    document = {"track": "物理科目组"}
    row = parse_ocr_cells(
        ["普通类本科批", "物理科目组", "1O02", "福建技术师范学院", "5OO选考化学", "51O", "中外合作"],
        2,
        document,
    )
    assert row["university_code"] == "1002"
    assert row["major_code"] == "500"
    assert row["min_score"] == 510
    assert row["tie_breaker"] == "官方备注：中外合作"


def test_fujian_score_consensus_prefers_cell_majority_over_full_page_watermark():
    assert score_ocr_consensus("109", ["601", "109", "601"]) == "601"
    assert score_ocr_consensus("565", ["", "", "565"]) == "565"
    assert score_ocr_consensus("109", ["601", "", ""]) is None


def test_fujian_ocr_row_inherits_code_for_repeated_university_and_repairs_fixed_group_code():
    document = {"track": "历史科目组"}
    row = parse_ocr_cells(
        ["普通类本科批", "科目组", "", "鞍山师范学院ee", "666不限选考科目", "515", ""],
        136,
        document,
        "2222",
        "鞍山师范学院",
    )
    assert row["university_code"] == "2222"
    assert row["university_name"] == "鞍山师范学院"
    assert row["major_code"] == "999"
    assert row["ocr_group_code_repaired"] is True


def test_fujian_combined_subject_group_keeps_official_code_and_repairs_truncated_word():
    document = {"track": "历史科目组"}
    row = parse_ocr_cells(
        ["普通类本科批", "历史科目组", "3301", "某大学", "617选考生物学且思想政", "520", ""],
        391,
        document,
    )
    assert row["major_code"] == "617"
    assert row["major_name"] == "历史类·617 选考生物学且思想政治"


def test_fujian_invalid_batch_group_or_score_fails_closed():
    document = {"track": "历史科目组"}
    with pytest.raises(RuntimeError, match="批次异常"):
        parse_ocr_cells(["专科批", "历史科目组", "1002", "福建大学", "999不限", "510", ""], 2, document)
    with pytest.raises(RuntimeError, match="选科要求异常"):
        parse_ocr_cells(["普通类本科批", "历史科目组", "1002", "福建大学", "999未知", "510", ""], 2, document)
    with pytest.raises(RuntimeError, match="投档最低分异常"):
        parse_ocr_cells(["普通类本科批", "历史科目组", "1002", "福建大学", "999不限选考科目", "未知", ""], 2, document)


def test_fujian_archive_verification_rejects_changed_member():
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("table.pdf", b"fixed-pdf")
    document = {
        "filename": "table.zip",
        "expected_pdf_filename": "table.pdf",
        "expected_pdf_size": 9,
        "expected_pdf_crc32": 0,
        "expected_pdf_sha256": "0" * 64,
    }
    with pytest.raises(RuntimeError, match="尺寸或CRC变化"):
        extract_verified_pdf(payload.getvalue(), document)
