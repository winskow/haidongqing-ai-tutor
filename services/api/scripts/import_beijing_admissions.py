"""Download, verify and import Beijing official undergraduate filing tables."""

from __future__ import annotations

import argparse
import html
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

MANIFEST_PATH = API_ROOT / "data_sources" / "beijing.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "beijing"
USER_AGENT = "HaidongqingAdmissionsData/0.22 (+official-source-verification)"
PDF_HEADERS = ["序号", "院校", "", "专业组", "", "总分", "语文", "数学", "外语", "三科选考", "其他要求"]
HTML_HEADERS = ["序号", "院校", "专业组", "总分", "语文", "数学", "外语", "三科选考", "其他要求"]


def parse_data_row(values: list[object], source_row: int) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 11:
        raise RuntimeError(f"北京投档表第 {source_row} 行列数变化：{cells}")
    sequence, university_code, university_name, group_code, requirement = cells[:5]
    if not sequence.isdigit() or not re.fullmatch(r"\d{4}", university_code) or not re.fullmatch(r"\d{2}", group_code) or not university_name:
        raise RuntimeError(f"北京投档表第 {source_row} 行关键字段异常：{cells}")
    score = optional_int(cells[5])
    if score is None:
        raise RuntimeError(f"北京投档表第 {source_row} 行缺少总分：{cells}")
    tie_values = [optional_int(value) for value in cells[6:10]]
    labels = ["语文", "数学", "外语", "三科选考"]
    tie_breaker = "；".join(f"{label}{value}" for label, value in zip(labels, tie_values, strict=True) if value is not None)
    if cells[10]:
        tie_breaker = "；".join(part for part in (tie_breaker, f"其他要求：{cells[10]}") if part)
    return {
        "source_row": int(sequence) + 1,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"本科普通批{group_code}专业组（{requirement or '不限'}）",
        "plan_count": None,
        "admitted_count": None,
        "min_score": score,
        "min_score_text": None,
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
            headers = [clean_cell(value) for value in table[0]]
            if headers != PDF_HEADERS:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in table[1:]:
                if any(clean_cell(value) for value in values):
                    rows.append(parse_data_row(values, len(rows) + 2))
    validate_row_count(document, rows)
    return rows


def parse_html(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    text = payload.decode("utf-8")
    tables = re.findall(r"<table.*?</table>", text, re.IGNORECASE | re.DOTALL)
    if len(tables) != 1:
        raise RuntimeError(f"{document['filename']} 表格数量变化：{len(tables)}")
    raw_rows = re.findall(r"<tr.*?</tr>", tables[0], re.IGNORECASE | re.DOTALL)
    parsed_rows = []
    for raw_row in raw_rows:
        cells = [
            clean_cell(html.unescape(re.sub(r"<[^>]+>", "", value)))
            for value in re.findall(r"<t[hd].*?</t[hd]>", raw_row, re.IGNORECASE | re.DOTALL)
        ]
        if not parsed_rows and len(cells) == 9:
            if cells != HTML_HEADERS:
                raise RuntimeError(f"{document['filename']} 表头变化：{cells}")
            parsed_rows.append({"header": True})
        elif cells:
            parsed_rows.append(parse_data_row(cells, len(parsed_rows) + 1))
    rows = [row for row in parsed_rows if "header" not in row]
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
            rows = parse_html(payload, document) if document["file_type"] == "html" else parse_pdf(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Beijing rows into {args.database}")


if __name__ == "__main__":
    main()
