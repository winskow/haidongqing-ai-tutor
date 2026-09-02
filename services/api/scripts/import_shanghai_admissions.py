"""Download, verify and import Shanghai official undergraduate filing PDFs."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "shanghai.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "shanghai"
USER_AGENT = "HaidongqingAdmissionsData/0.22 (+official-source-verification)"
TIE_BREAK_LABELS = ["语数", "语数最高", "外语", "选考最高", "选考次高", "选考最低", "公示加分"]


def parse_data_row(values: list[object], source_row: int) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 10:
        raise RuntimeError(f"上海投档表第 {source_row} 行列数变化：{cells}")
    group_full_code, group_name, raw_score = cells[:3]
    if not re.fullmatch(r"\d{5}", group_full_code) or not group_name:
        raise RuntimeError(f"上海投档表第 {source_row} 行关键字段异常：{cells}")
    min_score = optional_int(raw_score) if raw_score.isdigit() else None
    if min_score is None and raw_score != "580分及以上":
        raise RuntimeError(f"上海投档表第 {source_row} 行投档线异常：{raw_score!r}")
    tie_values = [optional_int(value) for value in cells[3:]]
    tie_breaker = "；".join(
        f"{label}{value}" for label, value in zip(TIE_BREAK_LABELS, tie_values, strict=True) if value is not None
    )
    if min_score is None:
        tie_breaker = "；".join(part for part in (f"投档线{raw_score}", tie_breaker) if part)
    group_code = group_full_code[-2:]
    return {
        "source_row": source_row,
        "university_code": group_full_code[:-2],
        "university_name": group_name,
        "major_code": group_code,
        "major_name": f"本科普通批{group_code}专业组",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": raw_score if min_score is None else None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker or None,
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows = []
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            first_headers = [clean_cell(value) for value in table[0][:3]]
            second_headers = [clean_cell(value) for value in table[1][3:]]
            if first_headers != ["院校专业组代码", "院校专业组名称", "投档线"] or second_headers != [
                "语文数学合计成绩", "语文或数学较高分", "外语成绩", "选考科目最高分", "选考科目次高分", "选考科目最低分", "公示加分",
            ]:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化")
            for values in table[2:]:
                if any(clean_cell(value) for value in values):
                    rows.append(parse_data_row(values, len(rows) + 2))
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
            rows = parse_pdf(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Shanghai rows into {args.database}")


if __name__ == "__main__":
    main()
