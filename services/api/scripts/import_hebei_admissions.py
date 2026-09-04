"""Download, verify and import Hebei official undergraduate filing tables."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "hebei.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "hebei"
USER_AGENT = "HaidongqingAdmissionsData/0.28 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
MAJOR_CODE = re.compile(r"^[0-9A-Z]{2}$")
TIE_LABELS = ["语数", "语数最高", "外语", "首选科目", "再选科目最高", "再选科目次高", "志愿号"]
FOOTER_PREFIX = "说明：1.投档成绩一般为高考总分"


def clean_excel_cell(value: object) -> str:
    """Normalize whitespace and Excel's escaped carriage-return marker."""
    return clean_cell(value).replace("_x000D_", "")


def expected_headers(document: dict[str, object]) -> list[str]:
    return [
        "院校代号", "院校名称", "专业代号", "专业名称", "投档最低分",
        str(document["expected_tie_header"]), "语数最高成绩", "外语成绩",
        "首选科目成绩", "再选科目最高成绩", "再选科目次高成绩", "志愿号", "备注",
    ]


def parse_data_row(values: list[object], source_row: int) -> dict[str, object]:
    cells = [clean_excel_cell(value) for value in values]
    if len(cells) != 13:
        raise RuntimeError(f"河北投档表第 {source_row} 行列数变化：{cells}")
    university_code, university_name, major_code, major_name = cells[:4]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"河北投档表第 {source_row} 行院校字段异常：{cells[:4]}")
    if not MAJOR_CODE.fullmatch(major_code) or not major_name:
        raise RuntimeError(f"河北投档表第 {source_row} 行专业字段异常：{cells[:4]}")
    min_score = optional_int(cells[4])
    tie_values = [optional_int(value) for value in cells[5:12]]
    if min_score is None and any(value is not None for value in tie_values):
        raise RuntimeError(f"河北投档表第 {source_row} 行空投档分仍含同分排序项：{cells}")
    if min_score is not None and any(value is None for value in tie_values):
        raise RuntimeError(f"河北投档表第 {source_row} 行同分排序项不完整：{cells}")
    tie_breaker = "；".join(
        f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True) if value is not None
    )
    if cells[12]:
        tie_breaker = "；".join(part for part in (tie_breaker, f"备注：{cells[12]}") if part)
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": major_code,
        "major_name": major_name,
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "控制线上无合格生源",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker or None,
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    if workbook.sheetnames != ["Sheet1"]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheetnames}")
    sheet = workbook.active
    if sheet.max_row != document["expected_worksheet_row_count"] or sheet.max_column != document["expected_worksheet_column_count"]:
        raise RuntimeError(f"{document['filename']} 工作表尺寸变化：{sheet.max_row}x{sheet.max_column}")
    title = clean_excel_cell(sheet.cell(1, 1).value)
    if title != document["title"]:
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    track = clean_excel_cell(sheet.cell(2, 7).value)
    if track != document["track"]:
        raise RuntimeError(f"{document['filename']} 科目组合变化：{track}")
    headers = [clean_excel_cell(sheet.cell(3, column).value) for column in range(1, 6)]
    headers.extend(clean_excel_cell(sheet.cell(5, column).value) for column in range(6, 13))
    headers.append(clean_excel_cell(sheet.cell(3, 13).value))
    if headers != expected_headers(document):
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    blank_row = [clean_excel_cell(sheet.cell(sheet.max_row - 1, column).value) for column in range(1, sheet.max_column + 1)]
    if any(blank_row):
        raise RuntimeError(f"{document['filename']} 数据区后的空行发生变化：{blank_row}")
    footer = [clean_excel_cell(sheet.cell(sheet.max_row, column).value) for column in range(1, sheet.max_column + 1)]
    if not footer[0].startswith(FOOTER_PREFIX) or any(footer[1:]):
        raise RuntimeError(f"{document['filename']} 说明行变化：{footer}")
    rows = [
        parse_data_row(list(values), source_row)
        for source_row, values in enumerate(
            sheet.iter_rows(min_row=6, max_row=sheet.max_row - 2, max_col=13, values_only=True), start=6,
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Hebei rows into {args.database}")


if __name__ == "__main__":
    main()
