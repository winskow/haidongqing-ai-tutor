import json

from scripts.import_liaoning_admissions import MANIFEST_PATH, parse_data_row, unwrap_workbook


def test_liaoning_manifest_pins_six_official_files():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents = manifest["documents"]
    assert manifest["province_code"] == "LN"
    assert [document["admission_year"] for document in documents] == [2024, 2024, 2025, 2025, 2026, 2026]
    assert [document["expected_row_count"] for document in documents] == [3674, 10624, 3504, 10969, 3421, 11628]
    assert sum(document["expected_row_count"] for document in documents) == 43820
    assert all(len(document["expected_sha256"]) == 64 for document in documents)
    assert all(document["page_url"].startswith("https://www.lnzsks.com/") for document in documents)


def test_liaoning_regular_row_keeps_score_and_tie_breaker_without_rank():
    row = parse_data_row(
        ["0003", "清华大学", "01", "文科试验班类", "685", "250", "130", "140", "95", "90", "80", "1"],
        6,
    )
    assert row
    assert row["university_name"] == "清华大学"
    assert row["min_score"] == 685
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("语数250")


def test_liaoning_zero_tie_values_are_not_misrepresented_as_filing_score():
    row = parse_data_row(
        ["0169", "鞍山师范学院", "1S", "地理科学(师范类)", "400", "0", "0", "0", "0", "0", "0", "0"],
        6,
    )
    assert row
    assert row["min_score"] is None
    assert row["min_score_text"] == "无投档考生"
    assert row["tie_breaker"] is None


def test_liaoning_zip_requires_exactly_one_xlsx():
    import io
    import zipfile

    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("readme.txt", "not a workbook")
    try:
        unwrap_workbook(payload.getvalue(), "zip_xlsx", "sample.zip")
    except RuntimeError as exc:
        assert "XLSX 数量变化" in str(exc)
    else:
        raise AssertionError("missing workbook must fail")
