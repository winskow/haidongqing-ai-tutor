"""Download, verify and import Ningxia official undergraduate B-stage filing data."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
from collections import Counter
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

MANIFEST_PATH = API_ROOT / "data_sources" / "ningxia.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "ningxia"
USER_AGENT = "HaidongqingAdmissionsData/0.33 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
GROUP = re.compile(r"^([0-9A-Za-z]{3})专业组\(选考科目([^)]+)\)(.*)$")
HEADER_TOP = ["院校代号", "院校名称", "专业组名称", "已投考生最低分", "同分排序项", "", "", "", "", ""]
HEADER_BOTTOM = ["", "", "", "", "语数之和", "语数最高", "外语", "首选科目", "再选最高", "再选次高"]
NAME_CORRECTIONS = {
    ("1260", "天津外国语大学滨海外事学"): "天津外国语大学滨海外事学院",
    ("1561", "内蒙古科技大学包头师范学"): "内蒙古科技大学包头师范学院",
    ("2352", "黑龙江工程学院昆仑旅游学"): "黑龙江工程学院昆仑旅游学院",
}


def repair_layout_cells(cells: list[str]) -> list[str]:
    repaired = list(cells)
    if repaired[3].startswith("划") and repaired[2].endswith("专项计"):
        repaired[2] += "划"
        repaired[3] = repaired[3][1:]
    if repaired[0] == "6513" and repaired[1] == "中国石油大学(北京)克拉玛" and repaired[2].startswith("依"):
        repaired[1] += "依"
        repaired[2] = repaired[2][1:]
    repaired[1] = NAME_CORRECTIONS.get((repaired[0], repaired[1]), repaired[1])
    return repaired


def parse_data_row(values: list[object], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 10:
        raise RuntimeError(f"宁夏投档表第 {source_row} 条列数变化：{cells}")
    cells = repair_layout_cells(cells)
    university_code, university_name, group_name, raw_score, *raw_ties = cells
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"宁夏投档表第 {source_row} 条院校字段异常：{cells}")
    group_match = GROUP.fullmatch(group_name)
    if not group_match:
        raise RuntimeError(f"宁夏投档表第 {source_row} 条专业组异常：{group_name!r}")
    if track not in {"历史类", "物理类"}:
        raise RuntimeError(f"宁夏投档表第 {source_row} 条科类异常：{track!r}")
    if not raw_score.isdigit() or not all(value.isdigit() for value in raw_ties):
        raise RuntimeError(f"宁夏投档表第 {source_row} 条分数或同分项异常：{cells}")
    min_score = int(raw_score)
    ties = [int(value) for value in raw_ties]
    if not 0 <= min_score <= 750 or not 0 <= ties[0] <= 300 or any(not 0 <= value <= 150 for value in ties[1:]):
        raise RuntimeError(f"宁夏投档表第 {source_row} 条分数或同分项越界：{cells}")
    component_total = ties[0] + sum(ties[2:])
    if min_score - component_total not in {0, 5, 10}:
        raise RuntimeError(f"宁夏投档表第 {source_row} 条总分与单科校验失败：{cells}")
    suffix = group_match.group(3)
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_match.group(1),
        "major_name": f"{track}·{group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": (
            f"语数之和{ties[0]}；语数最高{ties[1]}；外语{ties[2]}；首选科目{ties[3]}；"
            f"再选最高{ties[4]}；再选次高{ties[5]}"
            + (f"；入口类型：{suffix}" if suffix else "")
        ),
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    track_counts: Counter[str] = Counter()
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        if clean_cell(str(document["title"])) not in first_text or "普通类（历史）" not in first_text:
            raise RuntimeError(f"{document['filename']} 首页标题或科类变化")
        physics_text = clean_cell(pdf.pages[20].extract_text() or "")
        if "普通类（物理）" not in physics_text:
            raise RuntimeError(f"{document['filename']} 物理类起始页变化")
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            data_start = 0
            if page_number in {1, 21}:
                headers = [[clean_cell(value) for value in row] for row in table[:2]]
                if headers != [HEADER_TOP, HEADER_BOTTOM]:
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
                data_start = 2
            track = "历史类" if page_number <= 20 else "物理类"
            for values in table[data_start:]:
                cells = [clean_cell(value) for value in values]
                if not any(cells):
                    continue
                row = parse_data_row(values, len(rows) + 2, track)
                rows.append(row)
                track_counts[track] += 1
    expected_track_rows = {key: int(value) for key, value in document["expected_track_rows"].items()}
    if dict(track_counts) != expected_track_rows:
        raise RuntimeError(f"{document['filename']} 科类行数变化：{dict(track_counts)}")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Ningxia rows into {args.database}")


if __name__ == "__main__":
    main()
