"""Build a deterministic nationwide admission-data coverage audit from verified manifests."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .schemas import (
    AdmissionCoverageDimension,
    AdmissionCoverageReport,
    ProvinceAdmissionCoverage,
    ProvincePolicy,
)

DATA_SOURCES_DIR = Path(__file__).resolve().parents[1] / "data_sources"
TARGET_DIMENSIONS = ("批次控制线", "院校/专业组投档历史", "一分一段表", "当年招生计划")


def _status(years: list[int]) -> str:
    if not years:
        return "missing"
    return "covered" if len(years) >= 3 else "partial"


def build_admission_coverage_report(
    policies: list[ProvincePolicy], data_sources_dir: Path = DATA_SOURCES_DIR,
) -> AdmissionCoverageReport:
    manifests: dict[str, dict[str, list[dict[str, object]]]] = {}
    for path in sorted(data_sources_dir.glob("*.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        province_code = str(manifest["province_code"])
        kind = str(manifest.get("data_kind") or ("score_lines" if path.name.endswith("_score_lines.json") else "admission_history"))
        if kind not in {"score_lines", "admission_history", "rank_table", "admission_plan"}:
            raise ValueError(f"Unsupported admission data kind: {kind}")
        manifests.setdefault(province_code, {"score_lines": [], "admission_history": [], "rank_table": [], "admission_plan": []})[kind].extend(
            manifest.get("documents", [])
        )

    provinces: list[ProvinceAdmissionCoverage] = []
    for policy in policies:
        province_manifests = manifests.get(policy.code, {"score_lines": [], "admission_history": [], "rank_table": [], "admission_plan": []})
        score_documents = province_manifests["score_lines"]
        history_documents = province_manifests["admission_history"]
        score_years = sorted({int(document["admission_year"]) for document in score_documents}, reverse=True)
        history_years = sorted({int(document["admission_year"]) for document in history_documents}, reverse=True)
        score_line_count = sum(len(document.get("lines", [])) for document in score_documents)
        rank_documents = province_manifests["rank_table"]
        plan_documents = province_manifests["admission_plan"]
        rank_years = sorted({int(document["admission_year"]) for document in rank_documents}, reverse=True)
        plan_years = sorted({int(document["admission_year"]) for document in plan_documents}, reverse=True)
        rank_status = "covered" if policy.admission_year in rank_years else ("partial" if rank_years else "missing")
        plan_status = "covered" if policy.admission_year in plan_years else ("partial" if plan_years else "missing")

        dimensions = [
            AdmissionCoverageDimension(
                key="score_lines", label="批次控制线", status=_status(score_years), years=score_years,
                document_count=len(score_documents), record_count=score_line_count or None,
                note="三年及以上标记为已覆盖；不足三年标记为部分覆盖。",
            ),
            AdmissionCoverageDimension(
                key="admission_history", label="院校/专业组投档历史", status=_status(history_years),
                years=history_years, document_count=len(history_documents),
                note="按已核验来源清单统计；单一年份或单一批次仍属于部分覆盖。",
            ),
            AdmissionCoverageDimension(
                key="rank_table", label="一分一段表", status=rank_status, years=rank_years,
                document_count=len(rank_documents),
                record_count=sum(int(item.get("expected_row_count", 0)) for item in rank_documents) or None,
                note="当年结构化表为已覆盖；只有历史年份时为部分覆盖。",
            ),
            AdmissionCoverageDimension(
                key="admission_plan", label="当年招生计划", status=plan_status, years=plan_years,
                document_count=len(plan_documents),
                record_count=sum(int(item.get("expected_row_count", 0)) for item in plan_documents) or None,
                note="仅当前年度、官方可追溯的招生计划计为覆盖；演示专业不计入。",
            ),
        ]
        gaps = [dimension.label for dimension in dimensions if dimension.status != "covered"]
        if not history_years:
            level = "reference_only" if score_years else "uncovered"
            next_action = "优先接入院校或院校专业组投档历史，再补一分一段表与当年招生计划。"
        elif len(history_years) < 3:
            level = "history_partial"
            next_action = "优先补齐近三年投档历史，再接入批次线、一分一段表与当年招生计划。"
        else:
            level = "history_multi_year"
            next_action = f"优先补齐{'、'.join(gaps)}，满足真实推荐的数据前置条件。" if gaps else "四个核心维度已覆盖，等待范围兼容性复核。"
        provinces.append(ProvinceAdmissionCoverage(
            province_code=policy.code,
            province_name=policy.name,
            coverage_level=level,
            latest_year=max([*score_years, *history_years, *rank_years, *plan_years], default=None),
            official_recommendation_ready=False,
            dimensions=dimensions,
            gaps=gaps,
            next_action=next_action,
        ))

    return AdmissionCoverageReport(
        generated_at=date.today(),
        target_dimensions=list(TARGET_DIMENSIONS),
        total_provinces=len(provinces),
        basic_covered_provinces=sum(any(d.status != "missing" for d in item.dimensions[:2]) for item in provinces),
        history_provinces=sum(any(d.key == "admission_history" and d.status != "missing" for d in item.dimensions) for item in provinces),
        score_line_provinces=sum(any(d.key == "score_lines" and d.status != "missing" for d in item.dimensions) for item in provinces),
        rank_table_provinces=sum(any(d.key == "rank_table" and d.status == "covered" for d in item.dimensions) for item in provinces),
        admission_plan_provinces=sum(any(d.key == "admission_plan" and d.status == "covered" for d in item.dimensions) for item in provinces),
        official_recommendation_ready_provinces=sum(item.official_recommendation_ready for item in provinces),
        provinces=provinces,
    )
