"""Download, verify and import Hubei official undergraduate filing tables."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "hubei.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "hubei"
USER_AGENT = "HaidongqingAdmissionsData/0.26 (+official-source-verification)"
GROUP_CODE = re.compile(r"^[A-Z][0-9]{5}$")
TIE_LABELS = ["语数", "语数最高", "外语", "首选科目", "再选最高", "再选次高", "志愿号"]


def expected_headers(document: dict[str, object]) -> tuple[list[str], list[str]]:
    track_subject = str(document["track"]).removeprefix("首选")
    return (
        ["院校专业组代号", "院校专业组名称", "再选科目要求", str(document["expected_score_header"]), str(document["expected_tie_header"]), "", "", "", "", "", "", "备注"],
        ["", "", "", "", "语数之和", "语数最高", "外语", track_subject, "再选最高", "再选次高", "志愿号", ""],
    )


def parse_data_row(values: list[object], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 12:
        raise RuntimeError(f"湖北投档表第 {source_row} 行列数变化：{cells}")
    full_group_code, full_group_name, requirement, raw_score = cells[:4]
    if not GROUP_CODE.fullmatch(full_group_code) or not full_group_name:
        raise RuntimeError(f"湖北投档表第 {source_row} 行院校专业组字段异常：{cells}")
    university_code, group_code = full_group_code[:4], full_group_code[4:]
    marker = f"第{group_code}组"
    if marker not in full_group_name:
        raise RuntimeError(f"湖北投档表第 {source_row} 行专业组名称与代码不一致：{cells}")
    university_name = full_group_name.split(marker, 1)[0]
    if not university_name or track not in {"首选历史", "首选物理"}:
        raise RuntimeError(f"湖北投档表第 {source_row} 行院校或科类异常：{cells}")
    min_score = optional_int(raw_score)
    tie_values = [optional_int(value) for value in cells[4:11]]
    tie_breaker = "；".join(
        f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True) if value is not None
    )
    if cells[11]:
        tie_breaker = "；".join(part for part in (tie_breaker, f"备注：{cells[11]}") if part)
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track}·{full_group_name}（再选{requirement or '不限'}）",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "无出档考生",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker or None,
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows = []
    first_headers, second_headers = expected_headers(document)
    expected_no_table_pages = set(document.get("expected_no_table_pages", []))
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != document["expected_page_count"]:
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if page_number in expected_no_table_pages:
                if tables:
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页应为附注页，实际发现表格")
                continue
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            headers = [clean_cell(value) for value in table[0]]
            subheaders = [clean_cell(value) for value in table[1]]
            if headers != first_headers or subheaders != second_headers:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers} / {subheaders}")
            for values in table[2:]:
                if any(clean_cell(value) for value in values):
                    rows.append(parse_data_row(values, len(rows) + 3, str(document["track"])))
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Hubei rows into {args.database}")


if __name__ == "__main__":
    main()
