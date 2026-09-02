"""Shared helpers for verified provincial admission-history imports."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import httpx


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


def is_rotated_watermark(obj: dict[str, object]) -> bool:
    if obj.get("object_type") != "char":
        return False
    matrix = obj.get("matrix") or (1, 0, 0, 1)
    return abs(float(matrix[1])) > 0.01 or abs(float(matrix[2])) > 0.01


def fetch_verified_document(
    client: httpx.Client,
    document: dict[str, object],
    download_dir: Path,
    download: bool,
) -> tuple[bytes, str, int]:
    path = download_dir / str(document["filename"])
    if download or not path.exists():
        response = client.get(str(document["download_url"]))
        response.raise_for_status()
        path.write_bytes(response.content)
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document["expected_sha256"]:
        raise RuntimeError(f"{path.name} SHA-256 变化，停止导入：{digest}")
    return payload, digest, len(payload)


def validate_row_count(document: dict[str, object], rows: list[dict[str, object]]) -> None:
    if not rows:
        raise RuntimeError(f"{document['filename']} 未解析出投档记录")
    expected = document.get("expected_row_count")
    if expected is not None and len(rows) != expected:
        raise RuntimeError(f"{document['filename']} 有效行数变化：预期 {expected}，实际 {len(rows)}")


def replace_documents(
    db: sqlite3.Connection,
    manifest: dict[str, object],
    staged: list[tuple[dict[str, object], str, int, list[dict[str, object]]]],
) -> None:
    for document, digest, file_size, rows in staged:
        document_id = str(document["id"])
        db.execute("DELETE FROM admission_source_documents WHERE id=?", (document_id,))
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                document_id,
                manifest["province_code"],
                document["admission_year"],
                document["batch"],
                document["title"],
                document["page_url"],
                document["download_url"],
                digest,
                file_size,
                len(rows),
                datetime.now(timezone.utc).isoformat(),
                "official",
            ),
        )
        values = []
        for row in rows:
            source_row = int(row["source_row"])
            values.append(
                (
                    f"{document_id}-{source_row:05d}",
                    document_id,
                    manifest["province_code"],
                    document["admission_year"],
                    document["batch"],
                    source_row,
                    row["university_code"],
                    row["university_name"],
                    row["major_code"],
                    row["major_name"],
                    row.get("plan_count"),
                    row.get("admitted_count"),
                    row.get("min_score"),
                    row.get("min_score_text"),
                    row.get("min_rank"),
                    row.get("min_rank_text"),
                    row.get("tie_breaker"),
                    "official",
                )
            )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            values,
        )
