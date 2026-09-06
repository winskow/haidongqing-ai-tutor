import json

import pytest

from scripts.import_inner_mongolia_admissions import MANIFEST_PATH, parse_data_row


EXPECTED_FIELDS = sorted([
    "CXKM1", "CXKM2", "JHLBMC", "KLDM", "KLMC", "PCDM", "PCMC", "SXKM", "TDRS",
    "YXDH", "YXMC", "ZDF", "ZDF_SX", "ZDF_WY", "ZDF_YSZG", "ZDF_YSZH", "ZDF_YW",
    "ZGF", "ZYSX", "ZYZDH",
])


def sample_row():
    return {
        "CXKM1": "91", "CXKM2": "88", "JHLBMC": "普通类", "KLDM": "A", "KLMC": "历史类",
        "PCDM": "3", "PCMC": "本科批", "SXKM": "75", "TDRS": "55", "YXDH": "003 ",
        "YXMC": "中央民族大学", "ZDF": "615", "ZDF_SX": "98", "ZDF_WY": "133.5",
        "ZDF_YSZG": "129", "ZDF_YSZH": "227", "ZDF_YW": "129", "ZGF": "637",
        "ZYSX": "20", "ZYZDH": "001",
    }


def test_inner_mongolia_manifest_pins_official_json():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    document = manifest["documents"][0]
    assert manifest["province_code"] == "NM"
    assert document["admission_year"] == 2025
    assert document["expected_row_count"] == 3976
    assert len(document["expected_sha256"]) == 64
    assert document["page_url"].startswith("https://www.nm.zsks.cn/")
    assert document["download_url"].endswith("/data/td.json")


def test_inner_mongolia_row_preserves_group_scores_count_and_ties():
    row = parse_data_row(sample_row(), 1, EXPECTED_FIELDS)
    assert row["university_code"] == "003"
    assert row["major_code"] == "001"
    assert row["major_name"] == "历史类·专业组001（普通类）"
    assert row["admitted_count"] == 55
    assert row["min_score"] == 615
    assert row["min_rank"] is None
    assert row["tie_breaker"].startswith("最高分637；语数之和227；语数最高129；外语133.5")


def test_inner_mongolia_unknown_schema_and_out_of_range_score_fail_closed():
    changed = sample_row()
    changed["NEW_FIELD"] = "unexpected"
    with pytest.raises(RuntimeError, match="字段变化"):
        parse_data_row(changed, 1, EXPECTED_FIELDS)
    invalid = sample_row()
    invalid["ZDF"] = "999"
    with pytest.raises(RuntimeError, match="分数或人数越界"):
        parse_data_row(invalid, 1, EXPECTED_FIELDS)
