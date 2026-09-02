"""Verify Zhejiang official score-line pages and atomically refresh SQLite data."""

from __future__ import annotations

import argparse
import hashlib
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

MANIFEST_PATH = API_ROOT / "data_sources" / "zhejiang_score_lines.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
USER_AGENT = "HaidongqingAdmissionsData/0.21 (+official-source-verification)"


class TableParser(HTMLParser):
    """Extract table cells without adding a third-party HTML dependency."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self.visible_text: list[str] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table" and self._table is None:
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        self.visible_text.append(data)
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None


def verify_and_parse(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document["expected_sha256"]:
        raise RuntimeError(f"{document['title']} 页面 SHA-256 变化，停止导入：{digest}")
    if len(payload) != document["page_size"]:
        raise RuntimeError(f"{document['title']} 页面大小变化，停止导入：{len(payload)}")

    parser = TableParser()
    parser.feed(payload.decode("utf-8", errors="replace"))
    lines = list(document["lines"])
    first_score = str(next(line["score"] for line in lines if line["line_type"] == "ordinary_first_section"))
    second_score = str(next(line["score"] for line in lines if line["line_type"] == "ordinary_second_section"))
    expected_columns = int(document["expected_columns"])
    matching_tables = [
        table for table in parser.tables
        if len(table) >= 2
        and len(table[0]) == expected_columns
        and len(table[1]) == expected_columns
        and all(table[0])
        and table[1][1:] == [first_score, second_score]
    ]
    if len(matching_tables) != 1:
        raise RuntimeError(f"{document['title']} 普通类分段线表头、列数或数值发生变化")
    if len({line["line_type"] for line in lines}) != len(lines):
        raise RuntimeError(f"{document['title']} 清单包含重复 line_type")
    special_score = str(next(line["score"] for line in lines if line["line_type"] == "special_type_control"))
    visible_text = re.sub(r"\s+", " ", "".join(parser.visible_text))
    if special_score not in visible_text:
        raise RuntimeError(f"{document['title']} 未找到特殊类型招生控制线数值 {special_score}")
    return lines


def replace_documents(
    db: sqlite3.Connection,
    manifest: dict[str, object],
    staged: list[tuple[dict[str, object], bytes, list[dict[str, object]]]],
) -> None:
    """Replace the full manifest in one transaction; any failure rolls everything back."""
    with db:
        for document, payload, lines in staged:
            document_id = str(document["id"])
            db.execute("DELETE FROM admission_score_line_sources WHERE id=?", (document_id,))
            db.execute(
                "INSERT INTO admission_score_line_sources(id,province_code,admission_year,title,page_url,page_sha256,page_size,line_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    document_id, manifest["province_code"], document["admission_year"], document["title"],
                    document["page_url"], hashlib.sha256(payload).hexdigest(), len(payload), len(lines),
                    document["retrieved_at"], "official",
                ),
            )
            db.executemany(
                "INSERT INTO admission_score_lines(id,source_id,province_code,admission_year,category,line_type,line_name,score,note,data_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        f"{document_id}-{line['line_type']}", document_id, manifest["province_code"],
                        document["admission_year"], line["category"], line["line_type"], line["line_name"],
                        line["score"], line.get("note"), "official",
                    )
                    for line in lines
                ],
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    SQLiteRepository(args.database)
    staged = []
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for document in manifest["documents"]:
            response = client.get(document["page_url"])
            response.raise_for_status()
            lines = verify_and_parse(response.content, document)
            staged.append((document, response.content, lines))
            print(f"{document['id']}: {len(lines)} lines, sha256={hashlib.sha256(response.content).hexdigest()[:12]}...")
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
    print(f"Imported {sum(len(item[2]) for item in staged)} official Zhejiang score lines into {args.database}")


if __name__ == "__main__":
    main()
