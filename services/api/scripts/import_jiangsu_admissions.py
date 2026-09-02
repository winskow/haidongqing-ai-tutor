"""Download, verify and import Jiangsu official undergraduate filing tables."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pdfplumber
import xlrd

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402

MANIFEST_PATH = API_ROOT / "data_sources" / "jiangsu.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "jiangsu"
USER_AGENT = "HaidongqingAdmissionsData/0.21 (+official-source-verification)"
EXPECTED_HEADERS = [
    ["院校代号", "院校、专业组（再选科目要求）", "投档最低分", "投档最低分同分考生排序项", "", "", "", "", ""],
    ["", "", "", "(一)", "(二)", "(三)", "(四)", "(五)", "(六)"],
    ["", "", "", "语数成绩", "语数最高成绩", "外语成绩", "首选科目成绩", "再选科目最高成绩", "志愿号"],
]
TIE_BREAK_LABELS = ["语数", "语数最高", "外语", "首选科目", "再选最高", "志愿号"]
GROUP_PATTERN = re.compile(r"^(.*?)(\d{2})专业组(.*)$")


def clean_cell(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "".join(str(value or "").replace("\n", " ").split())


def optional_int(value: object) -> int | None:
    text = clean_cell(value)
    if not text or text in {"-", "—", "/"}:
        return None
    if not text.isdigit():
        raise RuntimeError(f"预期整数，实际为：{text!r}")
    return int(text)


def normalize_headers(rows: list[list[object]]) -> list[list[str]]:
    return [[clean_cell(value) for value in row] for row in rows]


def parse_data_row(values: list[object], document: dict[str, object], source_row: int) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 9:
        raise RuntimeError(f"{document['filename']} 第 {source_row} 行列数变化：{cells}")
    university_code, group_label = cells[0], cells[1]
    match = GROUP_PATTERN.fullmatch(group_label)
    if len(university_code) != 4 or not university_code.isdigit() or not match:
        raise RuntimeError(f"{document['filename']} 第 {source_row} 行关键字段异常：{cells}")
    group_code = match.group(2)
    details = match.group(3)
    tie_values = [optional_int(value) for value in cells[3:]]
    tie_breaker = "；".join(
        f"{label}{value}" for label, value in zip(TIE_BREAK_LABELS, tie_values, strict=True) if value is not None
    ) or None
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": match.group(1),
        "major_code": group_code,
        "major_name": f"{document['subject_category']}类{group_code}专业组{details}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": optional_int(cells[2]),
        "min_rank": None,
        "tie_breaker": tie_breaker,
    }


def is_watermark(obj: dict[str, object]) -> bool:
    if obj.get("object_type") != "char":
        return False
    matrix = obj.get("matrix") or (1, 0, 0, 1)
    return obj.get("fontname") == "SimHei" or abs(float(matrix[1])) > 0.01 or abs(float(matrix[2])) > 0.01


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    parsed: list[dict[str, object]] = []
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_watermark(obj)).extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            if normalize_headers(table[:3]) != EXPECTED_HEADERS:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{normalize_headers(table[:3])}")
            for values in table[3:]:
                if not any(clean_cell(value) for value in values):
                    continue
                parsed.append(parse_data_row(values, document, len(parsed) + 2))
    if not parsed:
        raise RuntimeError(f"{document['filename']} 未解析出投档记录")
    return parsed


def parse_xls(path: Path, document: dict[str, object]) -> list[dict[str, object]]:
    sheet = xlrd.open_workbook(path).sheet_by_index(0)
    if sheet.ncols != 9 or normalize_headers([sheet.row_values(i) for i in range(2, 5)]) != EXPECTED_HEADERS:
        raise RuntimeError(f"{path.name} 表头变化")
    parsed: list[dict[str, object]] = []
    for index in range(5, sheet.nrows):
        values = sheet.row_values(index)
        first = clean_cell(values[0])
        if not any(clean_cell(value) for value in values) or first.startswith("注："):
            continue
        parsed.append(parse_data_row(values, document, len(parsed) + 2))
    if not parsed:
        raise RuntimeError(f"{path.name} 未解析出投档记录")
    return parsed


def fetch_document(
    client: httpx.Client, document: dict[str, object], download_dir: Path, download: bool,
) -> tuple[Path, str, int]:
    path = download_dir / str(document["filename"])
    if download or not path.exists():
        response = client.get(str(document["download_url"]))
        response.raise_for_status()
        path.write_bytes(response.content)
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document["expected_sha256"]:
        raise RuntimeError(f"{path.name} SHA-256 变化，停止导入：{digest}")
    return path, digest, len(payload)


def replace_document(
    db: sqlite3.Connection, manifest: dict[str, object], document: dict[str, object],
    digest: str, file_size: int, rows: list[dict[str, object]],
) -> None:
    document_id = str(document["id"])
    db.execute("DELETE FROM admission_source_documents WHERE id=?", (document_id,))
    db.execute(
        "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            document_id, manifest["province_code"], document["admission_year"], document["batch"],
            document["title"], document["page_url"], document["download_url"], digest, file_size,
            len(rows), datetime.now(timezone.utc).isoformat(), "official",
        ),
    )
    payload = []
    for row in rows:
        result_id = f"{document_id}-{int(row['source_row']):05d}"
        payload.append((
            result_id, document_id, manifest["province_code"], document["admission_year"], document["batch"],
            row["source_row"], row["university_code"], row["university_name"], row["major_code"], row["major_name"],
            row["plan_count"], row["admitted_count"], row["min_score"], row["min_rank"], row["tie_breaker"], "official",
        ))
    db.executemany(
        "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        payload,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true", help="使用本地缓存，但仍核对文件哈希")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    SQLiteRepository(args.database)
    total = 0
    with httpx.Client(timeout=120, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        with sqlite3.connect(args.database) as db:
            db.execute("PRAGMA foreign_keys = ON")
            for document in manifest["documents"]:
                path, digest, size = fetch_document(client, document, args.download_dir, not args.no_download)
                rows = parse_pdf(path.read_bytes(), document) if document["file_type"] == "pdf" else parse_xls(path, document)
                replace_document(db, manifest, document, digest, size, rows)
                total += len(rows)
                print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
            db.commit()
    print(f"Imported {total} official Jiangsu rows into {args.database}")


if __name__ == "__main__":
    main()
