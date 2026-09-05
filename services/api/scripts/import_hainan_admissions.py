"""Download, verify and import Hainan official undergraduate filing tables."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from html.parser import HTMLParser
from pathlib import Path

import httpx
import xlrd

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

MANIFEST_PATH = API_ROOT / "data_sources" / "hainan.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "hainan"
USER_AGENT = "HaidongqingAdmissionsData/0.30 (+official-source-verification)"
COMBINED_CODE = re.compile(r"^\d{6}$")
GROUP_NAME = re.compile(r"^(.+)\((\d{2})\)$")
SUBJECT_CODE = re.compile(r"^(?:000|[4-9]{1,3})$")
SOURCE_NOTE = (
    "“科目要求”栏内4、5、6、7、8、9和000均为招生院校专业组对考生选考科目要求的代码。"
    "“4”表示物理科目，“5”表示化学科目，“6”表示生物科目，“7”表示思想政治科目，"
    "“8”表示历史科目，“9”表示地理科目，“000”表示不提选考科目。"
    "“科目要求”栏中二位数字若为“45”（从小到大排序），则表示物理、化学（2门科目考生选考其中一门即可报考）；"
    "若为“54”（从大到小排序），则表示物理、化学（2门科目考生均须选考方可报考），以此类推。"
)


class OfficialTableParser(HTMLParser):
    """Extract the official data rows while retaining source-level structure checks."""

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
                raise RuntimeError(f"海南官方表出现非法 colspan：{raw_colspan!r}")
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


def parse_data_row(values: list[object], source_row: int) -> dict[str, object]:
    cells = [clean_cell(value) for value in values]
    if len(cells) != 4:
        raise RuntimeError(f"海南投档表第 {source_row} 行列数变化：{cells}")
    combined_code, official_group_name, raw_score, subject_code = cells
    if not COMBINED_CODE.fullmatch(combined_code):
        raise RuntimeError(f"海南投档表第 {source_row} 行院校专业组代码异常：{combined_code!r}")
    name_match = GROUP_NAME.fullmatch(official_group_name)
    if not name_match or name_match.group(2) != combined_code[-2:]:
        raise RuntimeError(f"海南投档表第 {source_row} 行院校专业组名称异常：{official_group_name!r}")
    if not SUBJECT_CODE.fullmatch(subject_code) or (
        subject_code != "000" and len(set(subject_code)) != len(subject_code)
    ):
        raise RuntimeError(f"海南投档表第 {source_row} 行科目要求代码异常：{subject_code!r}")
    min_score = optional_int(raw_score)
    if min_score is None or not 0 <= min_score <= 900:
        raise RuntimeError(f"海南投档表第 {source_row} 行投档分异常：{raw_score!r}")
    return {
        "source_row": source_row,
        "university_code": combined_code[:4],
        "university_name": name_match.group(1),
        "major_code": combined_code[-2:],
        "major_name": official_group_name,
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": f"科目要求代码：{subject_code}",
    }


def validate_footer(filename: str, values: list[object]) -> None:
    cells = [clean_cell(value) for value in values]
    if cells != [clean_cell(SOURCE_NOTE), "", "", ""]:
        raise RuntimeError(f"{filename} 科目要求说明变化：{cells}")


def parse_html(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    if document["file_type"] != "html_utf8":
        raise RuntimeError(f"{document['filename']} 出现未知 HTML 类型：{document['file_type']}")
    try:
        page = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"{document['filename']} 不再是 UTF-8 编码") from exc
    parser = OfficialTableParser()
    parser.feed(page)
    parser.close()
    if parser.title != document["expected_page_title"]:
        raise RuntimeError(f"{document['filename']} 页面标题变化：{parser.title}")
    expected_table_count = int(document["expected_table_count"])
    if parser.table_count != expected_table_count:
        raise RuntimeError(f"{document['filename']} 表格数量变化：{parser.table_count}")
    if len(parser.rows) != int(document["expected_row_count"]) + 2:
        raise RuntimeError(f"{document['filename']} 原始表格行数变化：{len(parser.rows)}")
    if parser.rows[0] != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{parser.rows[0]}")
    validate_footer(str(document["filename"]), parser.rows[-1])
    rows = [
        parse_data_row([values[0], values[1], values[3], values[2]], source_row)
        for source_row, values in enumerate(parser.rows[1:-1], start=2)
    ]
    validate_row_count(document, rows)
    return rows


def parse_workbook(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    if document["file_type"] != "xls":
        raise RuntimeError(f"{document['filename']} 出现未知工作簿类型：{document['file_type']}")
    workbook = xlrd.open_workbook(file_contents=payload)
    if workbook.sheet_names() != [document["expected_sheet_name"]]:
        raise RuntimeError(f"{document['filename']} 工作表变化：{workbook.sheet_names()}")
    sheet = workbook.sheet_by_index(0)
    expected_size = (document["expected_worksheet_row_count"], document["expected_worksheet_column_count"])
    if (sheet.nrows, sheet.ncols) != expected_size:
        raise RuntimeError(f"{document['filename']} 工作表尺寸变化：{sheet.nrows}x{sheet.ncols}")
    title = clean_cell(sheet.cell_value(0, 0))
    if title != document["title"]:
        raise RuntimeError(f"{document['filename']} 标题变化：{title}")
    headers = [clean_cell(sheet.cell_value(1, column)) for column in range(sheet.ncols)]
    if headers != document["expected_headers"]:
        raise RuntimeError(f"{document['filename']} 表头变化：{headers}")
    validate_footer(str(document["filename"]), sheet.row_values(sheet.nrows - 1))
    rows = [
        parse_data_row(sheet.row_values(index), index + 1)
        for index in range(2, sheet.nrows - 1)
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
            rows = parse_html(payload, document) if document["file_type"] == "html_utf8" else parse_workbook(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Hainan rows into {args.database}")


if __name__ == "__main__":
    main()
