"""Download, verify and import Shandong official ordinary-admission XLS files."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "shandong.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "shandong"
USER_AGENT = "HaidongqingAdmissionsData/0.22 (+official-source-verification)"
MAJOR_PATTERN = re.compile(r"^([0-9A-Z]{2})\s*(.+)$")
UNIVERSITY_PATTERN = re.compile(r"^([0-9A-Z]{4})(.+)$")


def parse_row(values: list[object], source_row: int, has_subject_requirement: bool) -> dict[str, object] | None:
    cells = [clean_cell(value) for value in values]
    if not any(cells):
        return None
    if len(cells) == 5 and not cells[0]:
        cells = cells[1:]
    if len(cells) != 4:
        raise RuntimeError(f"山东投档表第 {source_row} 行列数变化：{cells}")
    major = MAJOR_PATTERN.fullmatch(cells[0])
    university = UNIVERSITY_PATTERN.fullmatch(cells[1])
    if not major or not university:
        raise RuntimeError(f"山东投档表第 {source_row} 行关键字段异常：{cells}")
    major_name = major.group(2)
    plan_count = None
    if has_subject_requirement:
        if cells[2]:
            major_name += f"（选考要求：{cells[2]}）"
    else:
        plan_count = optional_int(cells[2])
    raw_rank = cells[3]
    min_rank = optional_int(raw_rank) if raw_rank.isdigit() else None
    if min_rank is None and not re.fullmatch(r"前\d+名?", raw_rank):
        raise RuntimeError(f"山东投档表第 {source_row} 行最低位次异常：{raw_rank!r}")
    return {
        "source_row": source_row,
        "university_code": university.group(1),
        "university_name": university.group(2),
        "major_code": major.group(1),
        "major_name": major_name,
        "plan_count": plan_count,
        "admitted_count": None,
        "min_score": None,
        "min_score_text": None,
        "min_rank": min_rank,
        "min_rank_text": raw_rank if min_rank is None else None,
        "tie_breaker": None,
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    sheet = xlrd.open_workbook(file_contents=payload).sheet_by_index(0)
    header_row = int(document["header_row"])
    headers = [clean_cell(value) for value in sheet.row_values(header_row)]
    if len(headers) == 5 and not headers[0]:
        headers = headers[1:]
    if headers != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows = []
    for index in range(header_row + 1, sheet.nrows):
        row = parse_row(sheet.row_values(index), index + 1, bool(document["has_subject_requirement"]))
        if row:
            rows.append(row)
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Shandong rows into {args.database}")


if __name__ == "__main__":
    main()
