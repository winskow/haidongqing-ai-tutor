"""Download, verify and import Gansu official undergraduate C-stage filing tables."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

import httpx
import xlrd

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

MANIFEST_PATH = API_ROOT / "data_sources" / "gansu.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "gansu"
USER_AGENT = "HaidongqingAdmissionsData/0.34 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
GROUP_CODE = re.compile(r"^\d{3}$")
EXPECTED_HEADERS = [
    "院校代号", "院校名称", "院校专业组", "院校专业组名称", "投档最低分",
    "总分(不含政策性照顾加分)", "语文、数学之和", "语文或数学单科最高成绩",
    "外语单科成绩", "首选科目单科成绩", "再选科目单科最高成绩",
    "再选科目单科次高成绩", "志愿号",
]
TIE_LABELS = [
    "不含政策性照顾加分总分", "语数之和", "语数最高", "外语", "首选科目",
    "再选最高", "再选次高", "志愿号",
]
TIE_LIMITS = [750, 300, 150, 150, 100, 100, 100, 45]


def parse_data_row(values: list[object], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 13:
        raise RuntimeError(f"甘肃投档表第 {source_row} 行列数变化：{cells}")
    university_code, university_name, group_code, group_name = cells[:4]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"甘肃投档表第 {source_row} 行院校字段异常：{cells[:4]}")
    if not GROUP_CODE.fullmatch(group_code) or not group_name:
        raise RuntimeError(f"甘肃投档表第 {source_row} 行专业组字段异常：{cells[:4]}")

    min_score = optional_int(cells[4])
    tie_values = [optional_int(value) for value in cells[5:]]
    if min_score is None or any(value is None for value in tie_values):
        raise RuntimeError(f"甘肃投档表第 {source_row} 行投档分或同分排序项不完整：{cells}")
    if not 0 <= min_score <= 750:
        raise RuntimeError(f"甘肃投档表第 {source_row} 行投档最低分越界：{min_score}")
    if any(not 0 <= value <= limit for value, limit in zip(tie_values, TIE_LIMITS, strict=True)):
        raise RuntimeError(f"甘肃投档表第 {source_row} 行同分排序项越界：{cells[5:]}")

    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track}·{group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": "；".join(
            f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True)
        ),
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook = xlrd.open_workbook(file_contents=payload)
    expected_sheet = str(document["expected_sheet_name"])
    if workbook.sheet_names() != [expected_sheet]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheet_names()}")
    sheet = workbook.sheet_by_index(0)
    expected_size = (
        int(document["expected_worksheet_row_count"]),
        int(document["expected_worksheet_column_count"]),
    )
    if (sheet.nrows, sheet.ncols) != expected_size:
        raise RuntimeError(f"{document['filename']} 工作表尺寸变化：{sheet.nrows}x{sheet.ncols}")
    title = clean_cell(sheet.cell_value(0, 0))
    if title != clean_cell(document["title"]):
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    headers = [clean_cell(sheet.cell_value(1, column)) for column in range(sheet.ncols)]
    if headers != EXPECTED_HEADERS:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows = [
        parse_data_row(sheet.row_values(source_row - 1), source_row, str(document["track"]))
        for source_row in range(3, sheet.nrows + 1)
    ]
    keys = [(row["university_code"], row["major_code"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{document['filename']} 院校专业组代码出现重复")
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
            rows = parse_workbook(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Gansu rows into {args.database}")


if __name__ == "__main__":
    main()
