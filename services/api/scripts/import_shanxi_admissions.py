"""Download, verify and import Shanxi official undergraduate filing tables."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "shanxi.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "shanxi"
USER_AGENT = "HaidongqingAdmissionsData/0.31 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
GROUP = re.compile(r"^第(\d{3})组(?:\(.+\)?)?$")
SCORE = re.compile(r"^(\d{3})\.(\d{3})(\d{3})(\d{3})$")
SCORE_NOTE = "小数点后1-3位为语文与数学成绩之和，4-6位为语文或数学最高成绩，7-9位为外语成绩"
EMPTY_NOTE = "未投档的专业组投档最低分为空"


def parse_data_row(
    values: list[object],
    source_row: int,
    track: str,
    inherited_code: str = "",
    inherited_name: str = "",
) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 5:
        raise RuntimeError(f"山西投档表第 {source_row} 条列数变化：{cells}")
    raw_code, raw_name, actual_track, group_name, raw_score = cells
    if raw_name and not raw_code:
        raise RuntimeError(f"山西投档表第 {source_row} 条院校名称缺少代码：{cells}")
    university_code = raw_code or inherited_code
    university_name = raw_name or (f"官方表未列院校名称（代码{raw_code}）" if raw_code else inherited_name)
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"山西投档表第 {source_row} 条院校字段异常：{cells}")
    if actual_track != track or track not in {"历史类", "物理类"}:
        raise RuntimeError(f"山西投档表第 {source_row} 条科类异常：{actual_track!r}")
    group_match = GROUP.fullmatch(group_name)
    if not group_match:
        raise RuntimeError(f"山西投档表第 {source_row} 条专业组异常：{group_name!r}")

    min_score = None
    tie_breaker = None
    if raw_score:
        score_match = SCORE.fullmatch(raw_score)
        if not score_match:
            raise RuntimeError(f"山西投档表第 {source_row} 条最低分格式异常：{raw_score!r}")
        min_score, chinese_math, highest, foreign_language = map(int, score_match.groups())
        if not 0 <= min_score <= 750 or not 0 <= chinese_math <= 300 or not 0 <= highest <= 150 or not 0 <= foreign_language <= 150:
            raise RuntimeError(f"山西投档表第 {source_row} 条最低分或同分项越界：{raw_score!r}")
        tie_breaker = f"语数之和{chinese_math}；语数最高{highest}；外语{foreign_language}"
    if raw_code and not raw_name:
        tie_breaker = "；".join(part for part in (tie_breaker, "官方表院校名称为空") if part)

    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_match.group(1),
        "major_name": f"{track}·{group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "未投档",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    current_code = ""
    current_name = ""
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        expected_title = clean_cell(f"山西省 {document['admission_year']} 年普通高校招生院校专业组投档最低分")
        if expected_title not in first_text or clean_cell("批次：普通本科批第1页") not in first_text:
            raise RuntimeError(f"{document['filename']} 首页标题或批次变化")
        last_text = clean_cell(pdf.pages[-1].extract_text() or "")
        if clean_cell(SCORE_NOTE) not in last_text or clean_cell(EMPTY_NOTE) not in last_text:
            raise RuntimeError(f"{document['filename']} 官方说明变化")

        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            headers = [clean_cell(value) for value in table[0]]
            if headers != document["expected_headers"]:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in table[1:]:
                if not any(clean_cell(value) for value in values):
                    continue
                cells = [clean_cell(value) for value in values]
                row = parse_data_row(values, len(rows) + 2, str(document["track"]), current_code, current_name)
                rows.append(row)
                current_code = str(row["university_code"])
                current_name = str(row["university_name"])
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Shanxi rows into {args.database}")


if __name__ == "__main__":
    main()
