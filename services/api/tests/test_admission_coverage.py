import json
from pathlib import Path

from app.admission_coverage import build_admission_coverage_report
from app.admissions import PROVINCE_POLICIES


def test_nationwide_manifest_audit_exposes_depth_gaps_without_claiming_recommendation_readiness():
    report = build_admission_coverage_report([adapter.policy for adapter in PROVINCE_POLICIES.values()])
    assert report.total_provinces == 31
    assert report.basic_covered_provinces == 31
    assert report.history_provinces == 29
    assert report.score_line_provinces == 5
    assert report.rank_table_provinces == 2
    assert report.admission_plan_provinces == 0
    assert report.official_recommendation_ready_provinces == 0
    assert len(report.provinces) == 31

    henan = next(item for item in report.provinces if item.province_code == "HA")
    assert henan.coverage_level == "history_multi_year"
    assert henan.latest_year == 2025
    assert next(item for item in henan.dimensions if item.key == "score_lines").years == [2025]
    assert next(item for item in henan.dimensions if item.key == "admission_history").years == [2021, 2018, 2017]
    assert "院校/专业组投档历史" not in henan.gaps

    zhejiang = next(item for item in report.provinces if item.province_code == "ZJ")
    assert next(item for item in zhejiang.dimensions if item.key == "score_lines").status == "covered"
    assert next(item for item in zhejiang.dimensions if item.key == "admission_history").status == "covered"
    assert next(item for item in zhejiang.dimensions if item.key == "rank_table").status == "covered"
    assert not zhejiang.official_recommendation_ready
    assert "一分一段表" not in zhejiang.gaps
    assert "当年招生计划" in zhejiang.gaps


def test_every_manifest_maps_to_a_registered_province():
    registered = set(PROVINCE_POLICIES)
    data_sources = Path(__file__).resolve().parents[1] / "data_sources"
    manifest_codes = {
        json.loads(path.read_text(encoding="utf-8"))["province_code"]
        for path in data_sources.glob("*.json")
    }
    assert manifest_codes == registered
