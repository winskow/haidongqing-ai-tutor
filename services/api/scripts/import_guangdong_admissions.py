"""Download, verify and import Guangdong official undergraduate filing PDFs."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pdfplumber

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402

MANIFEST_PATH = API_ROOT / "data_sources" / "guangdong.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "guangdong"
USER_AGENT = "HaidongqingAdmissionsData/0.19 (+official-source-verification)"
EXPECTED_COLUMNS = ["院校代码", "院校名称", "专业组代码", "计划数", "投档人数", "投档最低分", "投档最低排位"]


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def clean_cell(value: object) -> str:
    return "".join(str(value or "").replace("\n", " ").split())


def optional_int(value: object) -> int | None:
    text = clean_cell(value)
    if not text or text in {"-", "—", "/"}:
        return None
    if not text.isdigit():
        raise RuntimeError(f"预期整数，实际为：{text!r}")
    return int(text)


def is_watermark(obj: dict[str, object]) -> bool:
    if obj.get("object_type") != "char":
        return False
    matrix = obj.get("matrix") or (1, 0, 0, 1)
    return obj.get("fontname") == "SimSun" or abs(float(matrix[1])) > 0.01 or abs(float(matrix[2])) > 0.01


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with pdfplumber.open(io.BytesIO(payload)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.filter(lambda obj: not is_watermark(obj)).extract_tables()
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0]
            headers = [clean_cell(value) for value in table[0]]
            if headers == EXPECTED_COLUMNS:
                data_rows = table[1:]
            elif len(headers) == len(EXPECTED_COLUMNS) and headers[0].isdigit():
                data_rows = table
            else:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            for values in data_rows:
                if not any(clean_cell(value) for value in values):
                    continue
                if len(values) != len(EXPECTED_COLUMNS):
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页列数变化：{values}")
                university_code = clean_cell(values[0])
                university_name = clean_cell(values[1])
                raw_group_code = clean_cell(values[2])
                group_match = re.fullmatch(r"([^\d]*)(\d{3})", raw_group_code)
                if group_match:
                    university_name += group_match.group(1)
                    group_code = group_match.group(2)
                else:
                    group_code = raw_group_code
                if not (university_code.isdigit() and group_code.isdigit() and university_name):
                    raise RuntimeError(f"{document['filename']} 第 {page_number} 页关键字段异常：{values}")
                rows.append({
                    "source_row": len(rows) + 2,
                    "university_code": university_code,
                    "university_name": university_name,
                    "major_code": group_code,
                    "major_name": f"{document['subject_category']}类专业组 {group_code}",
                    "plan_count": optional_int(values[3]),
                    "admitted_count": optional_int(values[4]),
                    "min_score": optional_int(values[5]),
                    "min_rank": optional_int(values[6]),
                })
    if not rows:
        raise RuntimeError(f"{document['filename']} 未解析出投档记录")
    return rows


def extract_archive_pdf(archive_payload: bytes, document: dict[str, object]) -> bytes:
    expected = str(document["expected_sha256"])
    with zipfile.ZipFile(io.BytesIO(archive_payload)) as archive:
        matches = []
        for member in archive.infolist():
            if member.is_dir() or not member.filename.lower().endswith(".pdf"):
                continue
            payload = archive.read(member)
            if sha256(payload) == expected:
                matches.append(payload)
    if len(matches) != 1:
        raise RuntimeError(f"{document['filename']} 在官方 ZIP 中的哈希匹配数量为 {len(matches)}")
    return matches[0]


def fetch_document(
    client: httpx.Client, document: dict[str, object], download_dir: Path, download: bool,
) -> tuple[Path, str, int]:
    path = download_dir / str(document["filename"])
    archive_filename = document.get("archive_filename")
    if archive_filename:
        archive_path = download_dir / str(archive_filename)
        if download or not archive_path.exists():
            response = client.get(str(document["download_url"]))
            response.raise_for_status()
            archive_path.write_bytes(response.content)
        archive_payload = archive_path.read_bytes()
        archive_digest = sha256(archive_payload)
        if archive_digest != document["expected_archive_sha256"]:
            raise RuntimeError(f"{archive_path.name} SHA-256 变化，停止导入：{archive_digest}")
        payload = extract_archive_pdf(archive_payload, document)
        path.write_bytes(payload)
    else:
        if download or not path.exists():
            response = client.get(str(document["download_url"]))
            response.raise_for_status()
            path.write_bytes(response.content)
        payload = path.read_bytes()
    digest = sha256(payload)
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
            row["plan_count"], row["admitted_count"], row["min_score"], row["min_rank"], "official",
        ))
    db.executemany(
        "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_rank,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
                rows = parse_pdf(path.read_bytes(), document)
                replace_document(db, manifest, document, digest, size, rows)
                total += len(rows)
                print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
            db.commit()
    print(f"Imported {total} official Guangdong rows into {args.database}")


if __name__ == "__main__":
    main()
