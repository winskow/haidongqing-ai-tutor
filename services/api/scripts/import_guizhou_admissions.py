"""Download, verify and import Guizhou official undergraduate filing tables."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "guizhou.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "guizhou"
USER_AGENT = "HaidongqingAdmissionsData/0.31 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
MAJOR_CODE = re.compile(r"^[0-9A-Z]{3}$")
NOTE_FRAGMENTS = ("表中空白处为无投档考生", "投档录取控制分数线按教育部有关规定执行")


def parse_data_row(values: list[object], headers: list[str], track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != len(headers):
        raise RuntimeError(f"贵州投档表列数变化：{cells}")
    fields = dict(zip(headers, cells, strict=True))
    sequence = fields["序号"]
    university_code = fields["院校代码"]
    university_name = fields["院校名称"]
    major_code = fields["专业代码"]
    major_name = fields["专业名称"]
    admission_type = fields["招考类型"]
    if not sequence.isdigit():
        raise RuntimeError(f"贵州投档表序号异常：{cells}")
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"贵州投档表院校字段异常：{cells}")
    if not MAJOR_CODE.fullmatch(major_code) or not major_name:
        raise RuntimeError(f"贵州投档表专业字段异常：{cells}")
    if not admission_type or track not in {"历史类", "物理类"}:
        raise RuntimeError(f"贵州投档表招考类型或科类异常：{cells}")

    plan_count = optional_int(fields.get("计划数"))
    admitted_count = optional_int(fields.get("投档人数", fields.get("投档数")))
    min_score = optional_int(fields["投档最低分"])
    min_rank = optional_int(fields["投档最低位次"])
    if plan_count is not None and plan_count <= 0:
        raise RuntimeError(f"贵州投档表计划数异常：{cells}")
    if (min_score is None) != (min_rank is None):
        raise RuntimeError(f"贵州投档表最低分与位次空值不一致：{cells}")
    if min_score is None:
        if admitted_count not in {None, 0}:
            raise RuntimeError(f"贵州投档表空投档字段不一致：{cells}")
    elif admitted_count is None or not 0 <= min_score <= 750 or min_rank <= 0 or admitted_count <= 0:
        raise RuntimeError(f"贵州投档表投档数据越界：{cells}")

    return {
        "source_row": int(sequence) + 1,
        "official_sequence": int(sequence),
        "university_code": university_code,
        "university_name": university_name,
        "major_code": major_code,
        "major_name": f"{track}·{major_name}（{admission_type}）",
        "plan_count": plan_count,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "无投档考生",
        "min_rank": min_rank,
        "min_rank_text": None if min_rank is not None else "无投档考生",
        "tie_breaker": f"招考类型：{admission_type}",
    }


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    headers = list(document["expected_headers"])
    expected_no_table_pages = set(document.get("expected_no_table_pages", []))
    header_count = 0
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        if len(pdf.pages) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf.pages)}")
        first_text = clean_cell(pdf.pages[0].extract_text() or "")
        if any(clean_cell(line) not in first_text for line in document["expected_title_lines"]):
            raise RuntimeError(f"{document['filename']} 首页标题或科类变化")
        last_text = clean_cell(pdf.pages[-1].extract_text() or "")
        if any(clean_cell(fragment) not in last_text for fragment in NOTE_FRAGMENTS):
            raise RuntimeError(f"{document['filename']} 官方备注变化")

        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_rotated_watermark(obj)).extract_tables()
            if page_number in expected_no_table_pages:
                if tables:
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页应为备注页，实际发现表格")
                continue
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            for values in tables[0]:
                cells = [clean_cell(value) for value in values]
                if not any(cells):
                    continue
                if cells[0] == "序号":
                    if cells != headers:
                        raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{cells}")
                    header_count += 1
                    continue
                rows.append(parse_data_row(values, headers, str(document["track"])))

    expected_sequences = list(range(1, int(document["expected_row_count"]) + 1))
    if [int(row["official_sequence"]) for row in rows] != expected_sequences:
        raise RuntimeError(f"{document['filename']} 官方序号不连续或行数变化")
    if header_count != int(document["expected_header_count"]):
        raise RuntimeError(f"{document['filename']} 表头出现次数变化：{header_count}")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Guizhou rows into {args.database}")


if __name__ == "__main__":
    main()
