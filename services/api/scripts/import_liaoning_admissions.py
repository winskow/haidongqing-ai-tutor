"""Download, verify and import Liaoning official undergraduate filing tables."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
import warnings
import zipfile
from pathlib import Path

import httpx
import msoffcrypto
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

MANIFEST_PATH = API_ROOT / "data_sources" / "liaoning.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "liaoning"
USER_AGENT = "HaidongqingAdmissionsData/0.23 (+official-source-verification)"
OFFICE_READ_ONLY_PASSWORD = "VelvetSweatshop"
OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
UNIVERSITY_CODE = re.compile(r"^[0-9A-Z]{4}$")
MAJOR_CODE = re.compile(r"^[0-9A-Z]{2}$")
TIE_LABELS = ["语数", "语数最高", "外语", "首选科目", "再选科目最高", "再选科目次高", "志愿号"]
warnings.filterwarnings("ignore", message="Cannot parse header or footer.*", category=UserWarning)


def unwrap_workbook(payload: bytes, file_type: str, filename: str) -> bytes:
    if file_type == "zip_xlsx":
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            members = [name for name in archive.namelist() if name.lower().endswith(".xlsx") and not name.endswith("/")]
            if len(members) != 1:
                raise RuntimeError(f"{filename} 内 XLSX 数量变化：{len(members)}")
            return archive.read(members[0])
    if file_type == "encrypted_xlsx":
        if not payload.startswith(OLE_SIGNATURE):
            raise RuntimeError(f"{filename} 不再是预期的 Office 加密容器")
        decrypted = io.BytesIO()
        office = msoffcrypto.OfficeFile(io.BytesIO(payload))
        office.load_key(password=OFFICE_READ_ONLY_PASSWORD, verify_password=True)
        office.decrypt(decrypted)
        return decrypted.getvalue()
    if file_type != "xlsx":
        raise RuntimeError(f"{filename} 出现未知文件类型：{file_type}")
    return payload


def parse_data_row(values: list[object], source_row: int) -> dict[str, object] | None:
    cells = [clean_cell(value) for value in values]
    if not any(cells):
        return None
    if len(cells) != 12:
        raise RuntimeError(f"辽宁投档表第 {source_row} 行列数变化：{cells}")
    university_code, university_name, major_code, major_name = cells[:4]
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"辽宁投档表第 {source_row} 行院校字段异常：{cells[:4]}")
    if not MAJOR_CODE.fullmatch(major_code) or not major_name:
        raise RuntimeError(f"辽宁投档表第 {source_row} 行专业字段异常：{cells[:4]}")
    score = optional_int(cells[4])
    if score is None:
        raise RuntimeError(f"辽宁投档表第 {source_row} 行缺少投档最低分")
    tie_values = [optional_int(value) for value in cells[5:]]
    no_admitted_candidate = all(value == 0 for value in tie_values)
    tie_breaker = None
    if not no_admitted_candidate:
        tie_breaker = "；".join(
            f"{label}{value}" for label, value in zip(TIE_LABELS, tie_values, strict=True) if value is not None
        )
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": major_code,
        "major_name": major_name,
        "plan_count": None,
        "admitted_count": None,
        "min_score": None if no_admitted_candidate else score,
        "min_score_text": "无投档考生" if no_admitted_candidate else None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    workbook_payload = unwrap_workbook(payload, str(document["file_type"]), str(document["filename"]))
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Cannot parse header or footer")
        workbook = openpyxl.load_workbook(io.BytesIO(workbook_payload), read_only=True, data_only=True)
    if workbook.sheetnames != [document["track"]]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheetnames}")
    sheet = workbook.active
    title = clean_cell(sheet.cell(1, 1).value)
    if title != clean_cell(document["title"]):
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    headers = [clean_cell(sheet.cell(3, column).value) for column in range(1, 6)]
    headers.extend(clean_cell(sheet.cell(5, column).value) for column in range(6, 13))
    if headers != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    rows = []
    for source_row, values in enumerate(sheet.iter_rows(min_row=6, max_col=12, values_only=True), start=6):
        row = parse_data_row(list(values), source_row)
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
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Liaoning rows into {args.database}")


if __name__ == "__main__":
    main()
