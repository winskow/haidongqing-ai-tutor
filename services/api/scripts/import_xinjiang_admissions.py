"""Download, verify and import Xinjiang official undergraduate filing PDFs."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "xinjiang.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "xinjiang"
USER_AGENT = "HaidongqingAdmissionsData/0.32 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
EXPECTED_HEADER = ["院校代号", "院校名称", "计划数", "投档人数", "最高投档分", "最低投档排序分", "", "", ""]


def subject_headers(track: str) -> list[str]:
    if track == "文史":
        return ["", "", "", "", "", "总分", "语文", "综合", "数学"]
    if track == "理工":
        return ["", "", "", "", "", "总分", "数学", "综合", "语文"]
    raise RuntimeError(f"新疆投档表未知科类：{track!r}")


def parse_data_row(values: list[object], source_row: int, document: dict[str, object]) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 9:
        raise RuntimeError(f"新疆投档表列数变化：{cells}")
    university_code, university_name = cells[:2]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"新疆投档表院校字段异常：{cells}")
    plan_count = optional_int(cells[2])
    admitted_count = optional_int(cells[3])
    if plan_count is None or plan_count <= 0 or admitted_count is None or admitted_count < 0:
        raise RuntimeError(f"新疆投档表计划或投档人数异常：{cells}")
    score_values = [optional_int(value) for value in cells[4:]]
    if admitted_count == 0:
        if any(value is not None for value in score_values):
            raise RuntimeError(f"新疆投档表零投档记录仍含分数：{cells}")
        max_score = min_score = None
        tie_breaker = None
    else:
        if any(value is None for value in score_values):
            raise RuntimeError(f"新疆投档表已投档记录缺少分数：{cells}")
        max_score, min_score, first, comprehensive, last = score_values
        if not 0 <= min_score <= max_score <= 750:
            raise RuntimeError(f"新疆投档表最高/最低分异常：{cells}")
        if not 0 <= first <= 150 or not 0 <= comprehensive <= 300 or not 0 <= last <= 150:
            raise RuntimeError(f"新疆投档表单科排序分越界：{cells}")
        labels = ("语文", "综合", "数学") if document["track"] == "文史" else ("数学", "综合", "语文")
        tie_breaker = f"最高投档分{max_score}；最低投档排序：总分{min_score}；{labels[0]}{first}；{labels[1]}{comprehensive}；{labels[2]}{last}"
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": document["major_code"],
        "major_name": f"{document['track']}·{document['batch'].split('·')[0]}院校投档",
        "plan_count": plan_count,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "无投档考生",
        "min_rank": None,
        "tie_breaker": tie_breaker,
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows = []
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        if any(clean_cell(line) not in first_text for line in document["expected_title_lines"]):
            raise RuntimeError(f"{document['filename']} 首页标题或科类变化")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if len(tables) != 1 or len(tables[0]) < 2:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格结构变化")
            headers = [[clean_cell(value) for value in row] for row in tables[0][:2]]
            if headers != [EXPECTED_HEADER, subject_headers(str(document["track"]))]:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in tables[0][2:]:
                if not UNIVERSITY_CODE.fullmatch(clean_cell(values[0])):
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页出现未知表格行：{values}")
                rows.append(parse_data_row(values, len(rows) + 3, document))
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Xinjiang rows into {args.database}")


if __name__ == "__main__":
    main()
