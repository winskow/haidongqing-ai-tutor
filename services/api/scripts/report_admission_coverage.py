"""Print the nationwide admission-data coverage and gap audit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.admission_coverage import build_admission_coverage_report  # noqa: E402
from app.admissions import PROVINCE_POLICIES  # noqa: E402


def build_report():
    return build_admission_coverage_report([adapter.policy for adapter in PROVINCE_POLICIES.values()])


def as_markdown() -> str:
    report = build_report()
    lines = [
        "# 全国升学数据覆盖审计",
        "",
        f"生成日期：{report.generated_at.isoformat()}",
        "",
        f"基础覆盖：{report.basic_covered_provinces}/{report.total_provinces}；"
        f"投档历史：{report.history_provinces}；批次线：{report.score_line_provinces}；"
        f"一分一段：{report.rank_table_provinces}；当年计划：{report.admission_plan_provinces}；"
        f"真实推荐就绪：{report.official_recommendation_ready_provinces}。",
        "",
        "| 地区 | 当前层级 | 最新年份 | 缺口 | 下一步 |",
        "|---|---|---:|---|---|",
    ]
    for item in report.provinces:
        lines.append(
            f"| {item.province_name} | {item.coverage_level} | {item.latest_year or '—'} | "
            f"{'、'.join(item.gaps) or '无'} | {item.next_action} |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()
    if args.format == "markdown":
        print(as_markdown())
        return
    print(json.dumps(build_report().model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
