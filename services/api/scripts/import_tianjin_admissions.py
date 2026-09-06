"""Download, verify and import Tianjin official undergraduate A-stage filing data."""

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
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "tianjin.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "tianjin"
USER_AGENT = "HaidongqingAdmissionsData/0.33 (+official-source-verification)"
GROUP_CODE = re.compile(r"^\d{6}$")
WITHDRAWN_NOTE = re.compile(r"^\d{3}\.\d{9}被退档$")
HEADER_TOP = ["序号", "院校专业组代码", "院校名称", "最低分（本科线：475）", "", "", ""]
HEADER_BOTTOM = ["", "", "", "总分", "语文", "数学", "外语"]


def parse_data_row(values: list[object], source_row: int) -> dict[str, object] | None:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 7:
        raise RuntimeError(f"天津投档表第 {source_row} 条列数变化：{cells}")
    sequence, combined_code, university_name, raw_score, chinese, mathematics, foreign_language = cells
    if not sequence.isdigit() or not GROUP_CODE.fullmatch(combined_code) or not university_name:
        raise RuntimeError(f"天津投档表第 {source_row} 条序号或院校字段异常：{cells}")
    if raw_score == "/":
        if [chinese, mathematics, foreign_language] != ["/", "/", "/"]:
            raise RuntimeError(f"天津投档表第 {source_row} 条空投档标记不完整：{cells}")
        return None

    min_score: int | None
    min_score_text: str | None
    if raw_score == "674分及以上":
        min_score = None
        min_score_text = raw_score
    elif raw_score.isdigit() and 0 <= int(raw_score) <= 750:
        min_score = int(raw_score)
        min_score_text = None
    else:
        raise RuntimeError(f"天津投档表第 {source_row} 条最低分异常：{raw_score!r}")

    components = [chinese, mathematics, foreign_language]
    if not all(value.isdigit() for value in components):
        raise RuntimeError(f"天津投档表第 {source_row} 条同分项异常：{cells}")
    component_scores = [int(value) for value in components]
    if any(not 0 <= value <= 150 for value in component_scores):
        raise RuntimeError(f"天津投档表第 {source_row} 条同分项越界：{cells}")
    return {
        "source_row": source_row,
        "official_sequence": int(sequence),
        "university_code": combined_code[:4],
        "university_name": university_name,
        "major_code": combined_code[4:],
        "major_name": f"综合改革·{university_name}{combined_code[4:]}专业组",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": min_score_text,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": f"语文{component_scores[0]}；数学{component_scores[1]}；外语{component_scores[2]}",
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    sequences: list[int] = []
    excluded_empty = 0
    withdrawn_notes = 0
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        if clean_cell(str(document["title"])) not in first_text:
            raise RuntimeError(f"{document['filename']} 首页标题变化")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            headers = [[clean_cell(value) for value in row] for row in table[:2]]
            if headers != [HEADER_TOP, HEADER_BOTTOM]:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in table[2:]:
                cells = [clean_cell(value) for value in values]
                if len(cells) != 7:
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页列数变化：{cells}")
                if not cells[0]:
                    if cells[:3] != ["", "", ""] or not WITHDRAWN_NOTE.fullmatch(cells[3]):
                        raise RuntimeError(f"{document['filename']} 第 {page_number} 页出现未知附注：{cells}")
                    withdrawn_notes += 1
                    continue
                row = parse_data_row(values, int(cells[0]) + 2)
                sequences.append(int(cells[0]))
                if row is None:
                    excluded_empty += 1
                else:
                    rows.append(row)
    expected_sequences = list(range(1, int(document["expected_sequence_count"]) + 1))
    if sequences != expected_sequences:
        raise RuntimeError(f"{document['filename']} 官方序号不连续")
    if excluded_empty != int(document["expected_excluded_empty_count"]):
        raise RuntimeError(f"{document['filename']} 空投档行数变化：{excluded_empty}")
    if withdrawn_notes != int(document["expected_withdrawn_note_count"]):
        raise RuntimeError(f"{document['filename']} 被退档附注数变化：{withdrawn_notes}")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Tianjin rows into {args.database}")


if __name__ == "__main__":
    main()
