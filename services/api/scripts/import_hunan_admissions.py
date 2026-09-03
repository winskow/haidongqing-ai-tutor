"""Download, verify and import Hunan official undergraduate filing tables."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import ssl
import sys
import warnings
import zipfile
from pathlib import Path

import httpx
import openpyxl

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

MANIFEST_PATH = API_ROOT / "data_sources" / "hunan.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "hunan"
USER_AGENT = "HaidongqingAdmissionsData/0.24 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^[0-9A-Z]{4}$")
GROUP_CODE = re.compile(r"^[0-9A-Z]{3}$")
TIE_LABELS = ["语数", "语数最高", "外语", "首选科目", "再选最高", "再选次高", "志愿号"]
STRICT_NAMESPACE_REPLACEMENTS = (
    (
        b"http://purl.oclc.org/ooxml/spreadsheetml/main",
        b"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    ),
    (
        b"http://purl.oclc.org/ooxml/officeDocument/relationships",
        b"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    ),
)
warnings.filterwarnings("ignore", message="File contains an invalid specification.*", category=UserWarning)
warnings.filterwarnings("ignore", message="Defined names for sheet index.*", category=UserWarning)


def official_source_ssl_context() -> ssl.SSLContext:
    """Keep certificate verification while accepting the official legacy TLS cipher set."""
    context = ssl.create_default_context()
    context.set_ciphers("DEFAULT:@SECLEVEL=1")
    return context


def normalize_strict_xlsx(payload: bytes) -> bytes:
    """Convert the official 2026 Strict OOXML namespaces in memory for openpyxl."""
    normalized = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as source, zipfile.ZipFile(normalized, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename.endswith((".xml", ".rels")):
                for strict, transitional in STRICT_NAMESPACE_REPLACEMENTS:
                    content = content.replace(strict, transitional)
            target.writestr(info, content)
    return normalized.getvalue()


def unwrap_workbook(payload: bytes, document: dict[str, object]) -> bytes:
    file_type = str(document["file_type"])
    if file_type == "xlsx":
        return payload
    if file_type != "zip_strict_xlsx":
        raise RuntimeError(f"{document['filename']} 出现未知文件类型：{file_type}")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = [name for name in archive.namelist() if name.lower().endswith(".xlsx") and not name.endswith("/")]
        if members != [document["expected_member"]]:
            raise RuntimeError(f"{document['filename']} 内 XLSX 文件变化：{members}")
        return normalize_strict_xlsx(archive.read(members[0]))


def parse_data_row(values: list[object], source_row: int, compact_layout: bool) -> dict[str, object] | None:
    cells = [clean_cell(value) for value in values]
    if not any(cells):
        return None
    expected_columns = 14 if compact_layout else 16
    if len(cells) != expected_columns:
        raise RuntimeError(f"湖南投档表第 {source_row} 行列数变化：{cells}")
    if compact_layout:
        track, university_code, university_name, group_code, group_name, raw_score, *rest = cells
    else:
        batch, plan_category, track, university_code, university_name, group_code, group_name, raw_score, *rest = cells
        if batch != "本科批(普通)" or plan_category != "普通类":
            raise RuntimeError(f"湖南投档表第 {source_row} 行批次字段异常：{cells[:3]}")
    if track not in {"普通类(首选历史)", "普通类(首选物理)"}:
        raise RuntimeError(f"湖南投档表第 {source_row} 行科类异常：{track!r}")
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"湖南投档表第 {source_row} 行院校字段异常：{cells}")
    if not GROUP_CODE.fullmatch(group_code) or not group_name:
        raise RuntimeError(f"湖南投档表第 {source_row} 行专业组字段异常：{cells}")
    min_score = optional_int(raw_score)
    tie_values = [optional_int(value) for value in rest[:7]]
    remark = rest[7]
    tie_breaker = "；".join(
        f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True) if value is not None
    )
    if remark:
        tie_breaker = "；".join(part for part in (tie_breaker, f"备注：{remark}") if part)
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track}·{group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "线上生源不足",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker or None,
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook_payload = unwrap_workbook(payload, document)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        workbook = openpyxl.load_workbook(io.BytesIO(workbook_payload), read_only=True, data_only=True)
    if workbook.sheetnames != [document["expected_sheet_name"]]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheetnames}")
    sheet = workbook.active
    title = clean_cell(sheet.cell(1, 1).value)
    if title != clean_cell(document["title"]):
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    compact_layout = document["file_type"] == "zip_strict_xlsx"
    column_count = 14 if compact_layout else 16
    headers = [clean_cell(sheet.cell(3, column).value) for column in range(1, column_count + 1)]
    if headers != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows = []
    for source_row, values in enumerate(sheet.iter_rows(min_row=4, max_col=column_count, values_only=True), start=4):
        row = parse_data_row(list(values), source_row, compact_layout)
        if row:
            rows.append(row)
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
    with httpx.Client(
        timeout=180,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
        verify=official_source_ssl_context(),
    ) as client:
        for document in manifest["documents"]:
            payload, digest, size = fetch_verified_document(client, document, args.download_dir, not args.no_download)
            rows = parse_workbook(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Hunan rows into {args.database}")


if __name__ == "__main__":
    main()
