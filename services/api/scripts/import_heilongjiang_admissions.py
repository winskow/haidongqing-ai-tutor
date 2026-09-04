"""Download, verify and import Heilongjiang official undergraduate filing tables."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
from pathlib import Path

import httpx
import openpyxl

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    clean_cell,
    fetch_verified_document,
    optional_int,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "heilongjiang.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "heilongjiang"
USER_AGENT = "HaidongqingAdmissionsData/0.29 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
GROUP_CODE = re.compile(r"^\d{3}$")
EXPECTED_HEADERS = [
    "科类", "院校代号", "院校名称", "专业组代号", "专业组名称", "投档分数",
    "语数之和", "语数最高", "外语", "首选科目", "再选最高", "再选次高",
]
TIE_LABELS = ["语数之和", "语数最高", "外语", "首选科目", "再选最高", "再选次高"]


def parse_data_row(values: list[object], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 12:
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行列数变化：{cells}")
    if cells[0] != track:
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行科类变化：{cells[0]}")
    university_code, university_name, group_code, group_name = cells[1:5]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行院校字段异常：{cells[1:5]}")
    if not GROUP_CODE.fullmatch(group_code) or not group_name:
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行专业组字段异常：{cells[1:5]}")
    min_score = optional_int(cells[5])
    tie_values = [optional_int(value) for value in cells[6:]]
    if min_score is None and any(value not in (None, 0) for value in tie_values):
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行空投档分仍含非零同分排序项：{cells}")
    if min_score is not None and any(value is None for value in tie_values):
        raise RuntimeError(f"黑龙江投档表第 {source_row} 行同分排序项不完整：{cells}")
    tie_breaker = None
    if min_score is not None:
        tie_breaker = "；".join(
            f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True)
        )
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": group_name,
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "未产生投档分",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    if workbook.sheetnames != ["Sheet1"]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheetnames}")
    sheet = workbook.active
    expected_size = (document["expected_worksheet_row_count"], document["expected_worksheet_column_count"])
    if (sheet.max_row, sheet.max_column) != expected_size:
        raise RuntimeError(f"{document['filename']} 工作表尺寸变化：{sheet.max_row}x{sheet.max_column}")
    title = clean_cell(sheet.cell(1, 1).value)
    if title != document["title"]:
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    headers = [clean_cell(sheet.cell(2, column).value) for column in range(1, 13)]
    if headers != EXPECTED_HEADERS:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows = [
        parse_data_row(list(values), source_row, str(document["track"]))
        for source_row, values in enumerate(
            sheet.iter_rows(min_row=3, max_col=12, values_only=True), start=3,
        )
    ]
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
            payload, digest, size = fetch_verified_document(client, document, args.download_dir, not args.no_download)
            rows = parse_workbook(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Heilongjiang rows into {args.database}")


if __name__ == "__main__":
    main()
