"""Download, verify and import Zhejiang official parallel-admission XLS files."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import httpx
import xlrd

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402

MANIFEST_PATH = API_ROOT / "data_sources" / "zhejiang.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "zhejiang"
USER_AGENT = "HaidongqingAdmissionsData/0.21 (+official-source-verification)"
EXPECTED_COLUMNS = ["学校代号", "学校名称", "专业代号", "专业名称", "计划数", "分数线", "位次"]


def clean_code(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def optional_int(value: object) -> int | None:
    text = str(value).strip()
    return int(float(text)) if text else None


def parse_row(values: list[object], source_row: int) -> dict[str, object] | None:
    university_code, university_name, major_code, major_name = (
        clean_code(values[0]), str(values[1]).strip(), clean_code(values[2]), str(values[3]).strip()
    )
    if not all((university_code, university_name, major_code, major_name)):
        return None
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": major_code,
        "major_name": major_name,
        "plan_count": optional_int(values[4]),
        "min_score": float(values[5]) if str(values[5]).strip() else None,
        "min_rank": optional_int(values[6]),
    }


def discover_download_url(client: httpx.Client, page_url: str) -> str:
    response = client.get(page_url)
    response.raise_for_status()
    match = re.search(r"(?:href=[\"']?)([^\"' >]*downfile\.jsp[^\"' >]*)", response.text, re.IGNORECASE)
    if not match:
        raise RuntimeError(f"未在官方页面找到 XLS 下载链接：{page_url}")
    return urljoin(page_url, html.unescape(match.group(1)))


def fetch_document(client: httpx.Client, document: dict[str, object], download_dir: Path, download: bool) -> tuple[Path, str, str, int]:
    path = download_dir / str(document["filename"])
    download_url = discover_download_url(client, str(document["page_url"]))
    if download or not path.exists():
        response = client.get(download_url)
        response.raise_for_status()
        path.write_bytes(response.content)
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document["expected_sha256"]:
        raise RuntimeError(f"{path.name} SHA-256 变化，停止导入：{digest}")
    return path, download_url, digest, len(payload)


def parse_workbook(path: Path) -> list[dict[str, object]]:
    sheet = xlrd.open_workbook(path).sheet_by_index(0)
    headers = [str(value).strip() for value in sheet.row_values(0)]
    if headers != EXPECTED_COLUMNS:
        raise RuntimeError(f"{path.name} 表头变化：{headers}")
    parsed = []
    for index in range(1, sheet.nrows):
        row = parse_row(sheet.row_values(index), index + 1)
        if row:
            parsed.append(row)
    return parsed


def replace_document(db: sqlite3.Connection, manifest: dict[str, object], document: dict[str, object], download_url: str, digest: str, file_size: int, rows: list[dict[str, object]]) -> None:
    document_id = str(document["id"])
    db.execute("DELETE FROM admission_source_documents WHERE id=?", (document_id,))
    db.execute(
        "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (document_id, manifest["province_code"], document["admission_year"], document["batch"], document["title"], document["page_url"], download_url, digest, file_size, len(rows), datetime.now(timezone.utc).isoformat(), "official"),
    )
    payload = []
    for row in rows:
        result_id = f"{document_id}-{int(row['source_row']):05d}"
        payload.append((
            result_id, document_id, manifest["province_code"], document["admission_year"], document["batch"],
            row["source_row"], row["university_code"], row["university_name"], row["major_code"], row["major_name"],
            row["plan_count"], row["min_score"], row["min_rank"], "official",
        ))
    db.executemany(
        "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,min_score,min_rank,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        payload,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true", help="使用本地缓存，但仍核对官网附件链接与文件哈希")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    SQLiteRepository(args.database)
    total = 0
    with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        with sqlite3.connect(args.database) as db:
            db.execute("PRAGMA foreign_keys = ON")
            for document in manifest["documents"]:
                path, download_url, digest, size = fetch_document(client, document, args.download_dir, not args.no_download)
                rows = parse_workbook(path)
                replace_document(db, manifest, document, download_url, digest, size, rows)
                total += len(rows)
                print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
            db.commit()
    print(f"Imported {total} official Zhejiang rows into {args.database}")


if __name__ == "__main__":
    main()
