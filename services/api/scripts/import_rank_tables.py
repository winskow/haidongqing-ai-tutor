"""Verify official rank-table files and seed normalized entries into SQLite."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import httpx
import pdfplumber
import xlrd

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402

DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
USER_AGENT = "HaidongqingAdmissionsData/0.43 (+official-rank-table-verification)"


def parse_zhejiang_pdf(payload: bytes, target: Path) -> list[dict[str, object]]:
    target.write_bytes(payload)
    rows: list[dict[str, object]] = []
    try:
        with pdfplumber.open(target) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    for cells in table[1:]:
                        if not cells or len(cells) < 3 or not cells[0]:
                            continue
                        score_text = re.sub(r"\D", "", cells[0] or "")
                        count_text = re.sub(r"\D", "", cells[1] or "")
                        cumulative_text = re.sub(r"\D", "", cells[2] or "")
                        if not score_text or not cumulative_text:
                            continue
                        score = int(score_text)
                        if 200 <= score <= 750:
                            cumulative = int(cumulative_text)
                            rows.append({
                                "source_row": len(rows) + 1,
                                "score": score,
                                "score_text": (cells[0] or "").replace("↑", "及以上"),
                                "count_at_score": int(count_text) if count_text else cumulative,
                                "cumulative_count": cumulative,
                            })
    finally:
        target.unlink(missing_ok=True)
    return rows


def parse_shandong_xls(payload: bytes) -> list[dict[str, object]]:
    sheet = xlrd.open_workbook(file_contents=payload).sheet_by_index(0)
    if sheet.row_values(1)[:3] != ["分数段", "全体", ""]:
        raise RuntimeError("山东一分一段表表头发生变化")
    rows: list[dict[str, object]] = []
    for row_number in range(3, sheet.nrows):
        value = sheet.cell_value(row_number, 0)
        if not isinstance(value, (int, float)) or not value:
            continue
        score = int(value)
        rows.append({
            "source_row": len(rows) + 1,
            "score": score,
            "score_text": str(score),
            "count_at_score": int(sheet.cell_value(row_number, 1) or 0),
            "cumulative_count": int(sheet.cell_value(row_number, 2) or 0),
        })
    return rows


def validate_rows(rows: list[dict[str, object]], expected_count: int) -> None:
    if len(rows) != expected_count:
        raise RuntimeError(f"一分一段表行数变化：expected={expected_count}, actual={len(rows)}")
    if not all(int(rows[index]["score"]) > int(rows[index + 1]["score"]) for index in range(len(rows) - 1)):
        raise RuntimeError("一分一段表分数不是严格递减")
    if not all(int(rows[index]["cumulative_count"]) <= int(rows[index + 1]["cumulative_count"]) for index in range(len(rows) - 1)):
        raise RuntimeError("一分一段表累计人数不是单调递增")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    manifests = sorted((API_ROOT / "data_sources").glob("*_rank_table.json"))
    temporary_pdf = API_ROOT / "data" / ".rank-table-verification.pdf"
    with httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for manifest_path in manifests:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for document in manifest["documents"]:
                response = client.get(document["download_url"])
                response.raise_for_status()
                payload = response.content
                digest = hashlib.sha256(payload).hexdigest()
                if digest != document["expected_sha256"] or len(payload) != document["file_size"]:
                    raise RuntimeError(f"{document['title']} 原件哈希或大小变化，停止导入：{digest}")
                if document["parser"] == "zhejiang_total_pdf":
                    rows = parse_zhejiang_pdf(payload, temporary_pdf)
                elif document["parser"] == "shandong_all_xls":
                    rows = parse_shandong_xls(payload)
                else:
                    raise RuntimeError(f"未知解析器：{document['parser']}")
                validate_rows(rows, int(document["expected_row_count"]))
                normalized = json.loads((manifest_path.parent / document["normalized_file"]).read_text(encoding="utf-8"))
                if rows != normalized:
                    raise RuntimeError(f"{document['title']} 解析结果与已复核规范化快照不一致")
                print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    print(f"Verified and imported rank tables into {args.database}")


if __name__ == "__main__":
    main()
