"""Download, verify and import Guangxi official undergraduate filing tables."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from html.parser import HTMLParser
from pathlib import Path

import httpx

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

MANIFEST_PATH = API_ROOT / "data_sources" / "guangxi.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "guangxi"
USER_AGENT = "HaidongqingAdmissionsData/0.25 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{5}$")
GROUP_CODE = re.compile(r"^\d{3}$")


class OfficialTableParser(HTMLParser):
    """Read the single data table and title without normalizing the source HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.rows: list[list[str]] = []
        self.table_count = 0
        self._in_title = False
        self._table_depth = 0
        self._in_row = False
        self._in_cell = False
        self._row: list[str] = []
        self._cell: list[str] = []
        self._colspan = 1

    @property
    def title(self) -> str:
        return clean_cell("".join(self.title_parts))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "table":
            self.table_count += 1
            self._table_depth += 1
        elif self._table_depth == 1 and tag == "tr":
            self._in_row = True
            self._row = []
        elif self._in_row and tag in {"td", "th"}:
            self._in_cell = True
            self._cell = []
            raw_colspan = attributes.get("colspan") or "1"
            if not raw_colspan.isdigit() or int(raw_colspan) < 1:
                raise RuntimeError(f"广西官方表出现非法 colspan：{raw_colspan!r}")
            self._colspan = int(raw_colspan)
        elif self._in_cell and tag == "br":
            self._cell.append(" ")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_cell:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif self._in_cell and tag in {"td", "th"}:
            self._row.append(clean_cell("".join(self._cell)))
            self._row.extend([""] * (self._colspan - 1))
            self._in_cell = False
        elif self._in_row and tag == "tr":
            self.rows.append(self._row)
            self._in_row = False
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1


def parse_data_row(values: list[str], source_row: int, track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 5:
        raise RuntimeError(f"广西投档表第 {source_row} 行列数变化：{cells}")
    university_code, university_name, group_code, raw_score, remark = cells
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"广西投档表第 {source_row} 行院校字段异常：{cells}")
    if not GROUP_CODE.fullmatch(group_code):
        raise RuntimeError(f"广西投档表第 {source_row} 行专业组字段异常：{cells}")
    if track not in {"首选历史", "首选物理"}:
        raise RuntimeError(f"广西投档表第 {source_row} 行科类异常：{track!r}")
    min_score = optional_int(raw_score)
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"普通类({track})·专业组 {group_code}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "无出档考生",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": f"备注：{remark}" if remark else None,
    }


def parse_page(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    if document["file_type"] != "html_gbk":
        raise RuntimeError(f"{document['filename']} 出现未知文件类型：{document['file_type']}")
    try:
        page = payload.decode("gbk")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"{document['filename']} 不再是 GBK 编码") from exc
    parser = OfficialTableParser()
    parser.feed(page)
    parser.close()
    if parser.title != document["title"]:
        raise RuntimeError(f"{document['filename']} 标题变化：{parser.title}")
    if parser.table_count != 1 or len(parser.rows) < 3:
        raise RuntimeError(f"{document['filename']} 表格结构变化：{parser.table_count} tables, {len(parser.rows)} rows")
    if any(parser.rows[0][index] for index in range(1, len(parser.rows[0]))):
        raise RuntimeError(f"{document['filename']} 说明行结构变化：{parser.rows[0]}")
    if parser.rows[1] != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{parser.rows[1]}")
    rows = [
        parse_data_row(values, source_row, str(document["track"]))
        for source_row, values in enumerate(parser.rows[2:], start=3)
    ]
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
            rows = parse_page(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Guangxi rows into {args.database}")


if __name__ == "__main__":
    main()
