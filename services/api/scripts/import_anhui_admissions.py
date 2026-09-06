"""Download, verify and import Anhui official 2024 undergraduate filing tables."""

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
    optional_int,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "anhui.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "anhui"
USER_AGENT = "HaidongqingAdmissionsData/0.35 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{3,4}$")
GROUP = re.compile(r"^(\d{3})\u4e13\u4e1a\u7ec4\(.+\)(?:\(.+\))*$")
EXPECTED_HEADERS = [
    "\u9662\u6821\u4ee3\u53f7", "\u9662\u6821\u540d\u79f0", "\u79d1\u7c7b", "\u9662\u6821\u4e13\u4e1a\u7ec4",
    "\u6295\u6863\u4eba\u6570", "\u6295\u6863\u6700\u4f4e\u5206", "\u6295\u6863\u6700\u4f4e\u5206\u540d\u6b21",
]


def repair_university_code(value: object) -> tuple[str, bool]:
    code = clean_cell(value)
    repaired = code.startswith("[") and UNIVERSITY_CODE.fullmatch(code[1:]) is not None
    if repaired:
        code = code[1:]
    return code, repaired


def repair_group(value: object) -> tuple[str, bool, bool]:
    group = clean_cell(value)
    repaired_glyph = "\u4e13\u5317\u7ec4" in group or "\u4e13\u4e1a\u4e1a\u7ec4)(" in group
    group = group.replace("\u4e13\u5317\u7ec4", "\u4e13\u4e1a\u7ec4").replace("\u4e13\u4e1a\u4e1a\u7ec4)(", "\u4e13\u4e1a\u7ec4(")
    repaired_tibet_suffix = group.endswith("\u975e\u897f\u85cf\u751f\u6e90\u5b9a\u5411\u897f\u85cf\u5c31")
    if repaired_tibet_suffix:
        group += "\u4e1a)"
    return group, repaired_glyph, repaired_tibet_suffix


def parse_data_row(
    values: list[object], source_row: int, document: dict[str, object],
) -> tuple[dict[str, object], tuple[int, int, int]]:
    if len(values) != len(EXPECTED_HEADERS):
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u5217\u6570\u53d8\u5316\uff1a{values}")
    cells = [clean_cell(value) for value in values]
    university_code, link_repaired = repair_university_code(cells[0])
    university_name = cells[1]
    pdf_track = cells[2]
    group_name, glyph_repaired, tibet_repaired = repair_group(cells[3])
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u9662\u6821\u5b57\u6bb5\u5f02\u5e38\uff1a{cells[:2]}")
    if pdf_track != document["pdf_track"]:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u79d1\u7c7b\u5f02\u5e38\uff1a{pdf_track}")
    group_match = GROUP.fullmatch(group_name)
    if group_match is None:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u4e13\u4e1a\u7ec4\u5f02\u5e38\uff1a{group_name}")

    admitted_count = optional_int(cells[4])
    min_score = optional_int(cells[5])
    min_rank = optional_int(cells[6])
    if admitted_count is None or admitted_count <= 0:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u6295\u6863\u4eba\u6570\u5f02\u5e38\uff1a{cells[4]}")
    if min_score is None or not 0 <= min_score <= 750:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u6295\u6863\u6700\u4f4e\u5206\u5f02\u5e38\uff1a{cells[5]}")
    if min_rank is None or min_rank <= 0:
        raise RuntimeError(f"\u5b89\u5fbd\u6295\u6863\u8868\u7b2c {source_row} \u6761\u6700\u4f4e\u5206\u540d\u6b21\u5f02\u5e38\uff1a{cells[6]}")

    row = {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_match.group(1),
        "major_name": f"{document['track']}\u00b7{group_name}",
        "plan_count": None,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": None,
        "min_rank": min_rank,
        "min_rank_text": None,
        "tie_breaker": None,
    }
    repairs = (int(link_repaired), int(glyph_repaired), int(tibet_repaired))
    return row, repairs


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    repair_totals = [0, 0, 0]
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        page_count = len(pdf.pages)
        if page_count != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} \u9875\u6570\u53d8\u5316\uff1a{page_count}")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} \u7b2c {page_number} \u9875\u8868\u683c\u6570\u91cf\u53d8\u5316\uff1a{len(tables)}")
            table = tables[0]
            expected_table_rows = int(
                document["expected_first_page_row_count"] if page_number == 1
                else document["expected_last_page_row_count"] if page_number == page_count
                else document["expected_full_page_row_count"]
            )
            if len(table) != expected_table_rows:
                raise RuntimeError(
                    f"{document['filename']} \u7b2c {page_number} \u9875\u8868\u683c\u884c\u6570\u53d8\u5316\uff1a"
                    f"\u9884\u671f {expected_table_rows}\uff0c\u5b9e\u9645 {len(table)}"
                )
            start = 0
            if page_number == 1:
                title = clean_cell(table[0][0])
                if title != clean_cell(document["title"]):
                    raise RuntimeError(f"{document['filename']} \u9996\u9875\u6807\u9898\u53d8\u5316\uff1a{title}")
                headers = [clean_cell(value) for value in table[1]]
                if headers != EXPECTED_HEADERS:
                    raise RuntimeError(f"{document['filename']} \u8868\u5934\u53d8\u5316\uff1a{headers}")
                start = 2
            for values in table[start:]:
                row, repairs = parse_data_row(values, len(rows) + 3, document)
                rows.append(row)
                for index, count in enumerate(repairs):
                    repair_totals[index] += count

    expected_repairs = [
        int(document["expected_link_prefix_repairs"]),
        int(document["expected_group_glyph_repairs"]),
        int(document["expected_tibet_suffix_repairs"]),
    ]
    if repair_totals != expected_repairs:
        raise RuntimeError(
            f"{document['filename']} PDF \u5b57\u5f62\u4fee\u590d\u8ba1\u6570\u53d8\u5316\uff1a"
            f"\u9884\u671f {expected_repairs}\uff0c\u5b9e\u9645 {repair_totals}"
        )
    keys = [(row["university_code"], row["major_code"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{document['filename']} \u9662\u6821\u4e13\u4e1a\u7ec4\u4ee3\u7801\u51fa\u73b0\u91cd\u590d")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Anhui rows into {args.database}")


if __name__ == "__main__":
    main()
