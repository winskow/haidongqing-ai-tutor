"""Download, verify and import Qinghai official 2024 undergraduate H-stage filing data."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

import httpx
import pdfplumber

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    clean_cell,
    fetch_verified_document,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "qinghai.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "qinghai"
USER_AGENT = "HaidongqingAdmissionsData/0.36 (+official-source-verification)"
EXPECTED_HEADER = "科类 计划类型 院校代号/名称 投档人数 最高分 最低分"
DATA_ROW = re.compile(
    r"^(文史|理工) 本科一段 (.+?) (\d{4}) (.+?) (\d+) "
    r"(\d{3}\.\d{9}) (\d{3}\.\d{9})$"
)
PLAN_CODES = {
    "普通班": "01",
    "预科班": "02",
    "藏文班": "03",
    "藏文预科班": "04",
    "蒙文班": "05",
    "中外合作办学专业计划 普通班": "06",
    "边防军人子女预科 普通班": "07",
    "特色班专业计划 普通班": "08",
}
TRACK_LABELS = {"文史": "文史类", "理工": "理工类"}


def parse_composite_score(value: str, source_row: int, field: str) -> int:
    if not re.fullmatch(r"\d{3}\.\d{9}", value):
        raise RuntimeError(f"青海投档表第 {source_row} 条{field}格式异常：{value!r}")
    total = int(value.split(".", 1)[0])
    if not 0 <= total <= 750:
        raise RuntimeError(f"青海投档表第 {source_row} 条{field}总分越界：{value!r}")
    return total


def parse_data_line(line: str, source_row: int) -> dict[str, object]:
    match = DATA_ROW.fullmatch(" ".join(line.split()))
    if match is None:
        raise RuntimeError(f"青海投档表第 {source_row} 条结构变化：{line!r}")
    track, plan_type, university_code, university_name, raw_count, max_score_text, min_score_text = match.groups()
    if plan_type not in PLAN_CODES:
        raise RuntimeError(f"青海投档表第 {source_row} 条计划类型异常：{plan_type!r}")
    if not university_name:
        raise RuntimeError(f"青海投档表第 {source_row} 条院校名称为空")
    admitted_count = int(raw_count)
    if admitted_count <= 0:
        raise RuntimeError(f"青海投档表第 {source_row} 条投档人数异常：{raw_count!r}")
    max_score = parse_composite_score(max_score_text, source_row, "最高分")
    min_score = parse_composite_score(min_score_text, source_row, "最低分")
    if min_score > max_score or Decimal(min_score_text) > Decimal(max_score_text):
        raise RuntimeError(f"青海投档表第 {source_row} 条最高分低于最低分")
    track_label = TRACK_LABELS[track]
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": PLAN_CODES[plan_type],
        "major_name": f"{track_label}·本科一段H段·{plan_type}",
        "plan_count": None,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": min_score_text,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": f"最高投档成绩原值：{max_score_text}；最低投档成绩原值：{min_score_text}",
        "track": track,
        "plan_type": plan_type,
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    track_counts: Counter[str] = Counter()
    plan_type_counts: Counter[str] = Counter()
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        if len(expected_page_rows) != len(pdf.pages):
            raise RuntimeError(f"{document['filename']} 页行数清单与页数不一致")
        for page_number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            compact_text = clean_cell(text)
            if EXPECTED_HEADER not in text:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化")
            if f"第{page_number}页，共{len(pdf.pages)}页" not in compact_text:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页页码变化")
            if page_number == 1 and clean_cell(str(document["title"])) not in compact_text:
                raise RuntimeError(f"{document['filename']} 首页标题变化")
            page_rows = []
            for line in text.splitlines():
                normalized = " ".join(line.split())
                if not normalized.startswith(("文史 本科一段 ", "理工 本科一段 ")):
                    continue
                row = parse_data_line(normalized, len(rows) + 3)
                page_rows.append(row)
                rows.append(row)
                track_counts[str(row.pop("track"))] += 1
                plan_type_counts[str(row.pop("plan_type"))] += 1
            if len(page_rows) != expected_page_rows[page_number - 1]:
                raise RuntimeError(
                    f"{document['filename']} 第 {page_number} 页有效行数变化："
                    f"预期 {expected_page_rows[page_number - 1]}，实际 {len(page_rows)}"
                )
        final_text = clean_cell(pdf.pages[-1].extract_text() or "")
        if "青海省教育招生考试院" not in final_text or "2024年7月21日" not in final_text:
            raise RuntimeError(f"{document['filename']} 末页落款或日期变化")

    expected_tracks = {key: int(value) for key, value in document["expected_track_rows"].items()}
    if dict(track_counts) != expected_tracks:
        raise RuntimeError(f"{document['filename']} 科类行数变化：{dict(track_counts)}")
    expected_plan_types = {
        key: int(value) for key, value in document["expected_plan_type_rows"].items()
    }
    if dict(plan_type_counts) != expected_plan_types:
        raise RuntimeError(f"{document['filename']} 计划类型行数变化：{dict(plan_type_counts)}")
    keys = [(row["university_code"], row["major_code"], row["major_name"].split("·", 1)[0]) for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{document['filename']} 科类、院校和计划类型组合出现重复")
    validate_row_count(document, rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    staged = []
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for document in manifest["documents"]:
            payload, digest, size = fetch_verified_document(
                client, document, args.download_dir, not args.no_download,
            )
            rows = parse_pdf(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Qinghai rows into {args.database}")


if __name__ == "__main__":
    main()
