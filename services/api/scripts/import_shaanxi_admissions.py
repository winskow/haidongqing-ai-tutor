"""Download, verify and import Shaanxi official undergraduate filing HTML tables."""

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

MANIFEST_PATH = API_ROOT / "data_sources" / "shaanxi.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "shaanxi"
USER_AGENT = "HaidongqingAdmissionsData/0.32 (+official-source-verification)"
UNIVERSITY_CODE = re.compile(r"^\d{4}$")
EXPECTED_HEADERS = ["序号", "科类", "院校代号", "院校名称", "计划数", "投档人数", "最低分", "最低位次"]


class OfficialTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.rows: list[list[str]] = []
        self.table_count = 0
        self._in_title = False
        self._table_depth = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    @property
    def title(self) -> str:
        return clean_cell("".join(self.title_parts))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = True
        elif tag == "table":
            self.table_count += 1
            self._table_depth += 1
        elif tag == "tr" and self._table_depth == 1:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        elif tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(clean_cell("".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1


def parse_data_row(values: list[str], track: str) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != len(EXPECTED_HEADERS):
        raise RuntimeError(f"陕西投档表列数变化：{cells}")
    sequence, actual_track, university_code, university_name = cells[:4]
    if not sequence.isdigit() or actual_track != track:
        raise RuntimeError(f"陕西投档表序号或科类异常：{cells}")
    if not UNIVERSITY_CODE.fullmatch(university_code) or not university_name:
        raise RuntimeError(f"陕西投档表院校字段异常：{cells}")
    plan_count, admitted_count, min_score, min_rank = (optional_int(value) for value in cells[4:])
    if plan_count is None or plan_count <= 0 or admitted_count is None or admitted_count < 0:
        raise RuntimeError(f"陕西投档表数值越界：{cells}")
    if admitted_count == 0:
        if min_score is not None or min_rank is not None:
            raise RuntimeError(f"陕西投档表零投档记录仍含分数或位次：{cells}")
    elif min_score is None or min_rank is None or not 0 <= min_score <= 750 or min_rank <= 0:
        raise RuntimeError(f"陕西投档表投档分或位次异常：{cells}")
    return {
        "source_row": int(sequence) + 1,
        "official_sequence": int(sequence),
        "university_code": university_code,
        "university_name": university_name,
        "major_code": "W01" if track == "文史" else "L01",
        "major_name": f"{track}·本科一批院校投档",
        "plan_count": plan_count,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "无投档考生",
        "min_rank": min_rank,
        "min_rank_text": None if min_rank is not None else "无投档考生",
    }


def parse_page(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    try:
        page = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise RuntimeError(f"{document['filename']} 不再是 UTF-8 编码") from error
    parser = OfficialTableParser()
    parser.feed(page)
    parser.close()
    if parser.title != document["title"]:
        raise RuntimeError(f"{document['filename']} 标题变化：{parser.title!r}")
    if parser.table_count != 1 or not parser.rows or parser.rows[0] != EXPECTED_HEADERS:
        raise RuntimeError(f"{document['filename']} 表格或表头变化")
    rows = [parse_data_row(values, str(document["track"])) for values in parser.rows[1:]]
    if [row["official_sequence"] for row in rows] != list(range(1, len(rows) + 1)):
        raise RuntimeError(f"{document['filename']} 官方序号不连续")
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
    print(f"Imported {sum(len(item[3]) for item in staged)} official Shaanxi rows into {args.database}")


if __name__ == "__main__":
    main()
