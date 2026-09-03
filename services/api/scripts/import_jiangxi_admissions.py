"""Download, verify and import Jiangxi official undergraduate filing tables."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
from pathlib import Path

import httpx
import pdfplumber
import xlrd

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    clean_cell,
    fetch_verified_document,
    is_rotated_watermark,
    optional_int,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "jiangxi.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "jiangxi"
USER_AGENT = "HaidongqingAdmissionsData/0.26 (+official-source-verification)"
REGULAR_TRACKS = {"历史类", "物理类"}
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
GROUP_CODE = re.compile(r"^[0-9A-Z]{3}$")


def parse_data_row(values: list[object], expected_columns: int) -> dict[str, object] | None:
    cells = [clean_cell(value) for value in values]
    if len(cells) != expected_columns:
        raise RuntimeError(f"江西投档表列数变化：{cells}")
    sequence, track, university_code, university_name, group_code, group_name, raw_score, raw_rank, *rest = cells
    if not sequence.isdigit():
        raise RuntimeError(f"江西投档表序号异常：{cells}")
    if track not in REGULAR_TRACKS | {"三校生类"}:
        raise RuntimeError(f"江西投档表科类异常：{track!r}")
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"江西投档表院校字段异常：{cells}")
    if not GROUP_CODE.fullmatch(group_code) or not group_name:
        raise RuntimeError(f"江西投档表专业组字段异常：{cells}")
    min_score = optional_int(raw_score)
    min_rank = optional_int(raw_rank)
    if min_score is None or min_rank is None:
        raise RuntimeError(f"江西投档表记录缺少投档分或位次：{cells}")
    if track == "三校生类":
        return None
    remark = rest[0] if rest else ""
    return {
        "source_row": int(sequence) + 1,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track}·{group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None,
        "min_rank": min_rank,
        "min_rank_text": None,
        "tie_breaker": f"备注：{remark}" if remark else None,
    }


def validate_source_rows(document: dict[str, object], sequences: list[int], rows: list[dict[str, object]]) -> None:
    expected_source_rows = int(document["expected_source_row_count"])
    if sequences != list(range(1, expected_source_rows + 1)):
        raise RuntimeError(f"{document['filename']} 原始序号不连续或行数变化")
    validate_row_count(document, rows)


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    sequences: list[int] = []
    expected_headers = list(document["expected_headers"])
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != document["expected_page_count"]:
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            headers = [clean_cell(value) for value in table[0]]
            if headers != expected_headers:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in table[1:]:
                cells = [clean_cell(value) for value in values]
                if not any(cells):
                    continue
                if not cells[0].isdigit():
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页出现非数据行：{cells}")
                sequences.append(int(cells[0]))
                row = parse_data_row(values, len(expected_headers))
                if row:
                    rows.append(row)
    validate_source_rows(document, sequences, rows)
    return rows


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook = xlrd.open_workbook(file_contents=payload)
    if workbook.sheet_names() != [document["expected_sheet_name"]]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheet_names()}")
    sheet = workbook.sheet_by_index(0)
    title = clean_cell(sheet.cell_value(0, 0))
    if title != clean_cell(document["title"]):
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    expected_headers = list(document["expected_headers"])
    headers = [clean_cell(sheet.cell_value(1, column)) for column in range(sheet.ncols)]
    if headers != expected_headers:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows: list[dict[str, object]] = []
    sequences: list[int] = []
    for source_row in range(2, sheet.nrows):
        values = sheet.row_values(source_row)
        if not any(clean_cell(value) for value in values):
            continue
        sequence = clean_cell(values[0])
        if not sequence.isdigit():
            raise RuntimeError(f"{document['filename']} 第 {source_row + 1} 行序号异常：{sequence!r}")
        sequences.append(int(sequence))
        row = parse_data_row(values, len(expected_headers))
        if row:
            rows.append(row)
    validate_source_rows(document, sequences, rows)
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
            rows = parse_pdf(payload, document) if document["file_type"] == "pdf" else parse_workbook(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Jiangxi rows into {args.database}")


if __name__ == "__main__":
    main()
