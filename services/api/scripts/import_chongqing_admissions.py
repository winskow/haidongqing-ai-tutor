"""Download, verify and import Chongqing official undergraduate filing PDFs."""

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
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "chongqing.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "chongqing"
USER_AGENT = "HaidongqingAdmissionsData/0.32 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^[0-9A-Z]{4}$")
MAJOR_CODE = re.compile(r"^[0-9A-Z]{3}$")
EXPECTED_HEADER_ROWS = [
    ["院校代号", "院校名称", "专业代号", "专业名称", "投档最低分", "投档最低分同分排序项", "", "", ""],
    ["", "", "", "", "", "（前4项）", "", "", ""],
    ["", "", "", "", "", "语数之和", "语数最高", "外语", "首选科目"],
]


def parse_three_tie_values(value: str) -> tuple[int, int, int] | None:
    """Recover three values whose glyphs may cross PDF table cell borders."""
    if not value or not value.isdigit() or len(value) < 7:
        return None
    total = int(value[:3])
    candidates = []
    for split in range(4, len(value)):
        highest = int(value[3:split])
        foreign_language = int(value[split:])
        if 100 <= total <= 300 and (total + 1) // 2 <= highest <= 150 and 0 <= foreign_language <= 150:
            candidates.append((total, highest, foreign_language))
    if len(candidates) != 1:
        return None
    return candidates[0]


def parse_tie_breaker(cells: list[str]) -> str | None:
    combined = "".join(cells[5:8])
    first_choice_text = cells[8]
    values = parse_three_tie_values(combined)
    if values is None and combined and not first_choice_text:
        candidates = []
        for width in range(1, min(3, len(combined)) + 1):
            choice_text = combined[-width:]
            recovered = parse_three_tie_values(combined[:-width])
            if recovered is not None and choice_text.isdigit() and 0 <= int(choice_text) <= 100:
                candidates.append((*recovered, int(choice_text)))
        if len(candidates) == 1:
            total, highest, foreign_language, first_choice = candidates[0]
            return f"语数之和{total}；语数最高{highest}；外语{foreign_language}；首选科目{first_choice}"
    if not combined and not first_choice_text:
        return None
    if values is None or not first_choice_text.isdigit() or not 0 <= int(first_choice_text) <= 100:
        raise RuntimeError(f"重庆投档表同分排序项异常：{cells}")
    total, highest, foreign_language = values
    return f"语数之和{total}；语数最高{highest}；外语{foreign_language}；首选科目{int(first_choice_text)}"


def parse_data_row(values: list[object], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 9:
        raise RuntimeError(f"重庆投档表列数变化：{cells}")
    university_code, university_name, major_code, major_name, score_text = cells[:5]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"重庆投档表院校字段异常：{cells}")
    if not MAJOR_CODE.fullmatch(major_code) or not major_name:
        raise RuntimeError(f"重庆投档表专业字段异常：{cells}")
    if not score_text.isdigit():
        raise RuntimeError(f"重庆投档表投档分异常：{cells}")
    min_score = int(score_text)
    if min_score < 400:
        spill = re.search(r"(?P<digit>\d)$", major_name)
        if spill:
            repaired = int(f"{spill.group('digit')}{score_text}")
            if 400 <= repaired <= 750:
                min_score = repaired
                major_name = major_name[:-1]
    if not 400 <= min_score <= 750 or not major_name:
        raise RuntimeError(f"重庆投档表投档分越界：{cells}")
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": major_code,
        "major_name": f"{track}·{major_name}",
        "min_score": min_score,
        "min_rank": None,
        "tie_breaker": parse_tie_breaker(cells),
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows = []
    header_count = 0
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        if any(clean_cell(line) not in first_text for line in document["expected_title_lines"]):
            raise RuntimeError(f"{document['filename']} 首页标题或科类变化")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if len(tables) != 1 or len(tables[0]) < 4:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格结构变化")
            headers = [[clean_cell(value) for value in row] for row in tables[0][:3]]
            if headers != EXPECTED_HEADER_ROWS:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            header_count += 1
            for values in tables[0][3:]:
                if any(clean_cell(value) for value in values):
                    rows.append(parse_data_row(values, len(rows) + 4, str(document["track"])))
    if header_count != int(document["expected_page_count"]):
        raise RuntimeError(f"{document['filename']} 表头页数变化：{header_count}")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Chongqing rows into {args.database}")


if __name__ == "__main__":
    main()
