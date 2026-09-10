"""Download, verify and import Henan official first-batch filing lines."""

from __future__ import annotations

import argparse
import bisect
from collections import Counter
import io
import json
import re
import sqlite3
import sys
from pathlib import Path

import cv2
import httpx
import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import fetch_verified_document, replace_documents  # noqa: E402

MANIFEST_PATH = API_ROOT / "data_sources" / "henan.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "henan"
USER_AGENT = "HaidongqingAdmissionsData/0.45 (+official-source-verification)"
CODE_REPAIRS = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "B": "8"})


def normalized(value: object) -> str:
    return "".join(str(value or "").replace("（", "(").replace("）", ")").split())


def detect_grid(image, expected_rows: int, expected_grid_x: list[int]) -> tuple[list[float], list[float]]:
    binary = cv2.threshold(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), 200, 255, cv2.THRESH_BINARY_INV)[1]
    horizontal = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (80, 1)))
    y_lines = []
    for contour in cv2.findContours(horizontal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if width > image.shape[1] * 0.7:
            y_lines.append(y + height / 2)
    y_lines.sort()
    if len(y_lines) != expected_rows + 2:
        raise RuntimeError(f"河南投档表横线/行数变化：{len(y_lines)} / {expected_rows}")
    vertical = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 80)))
    x_lines = []
    for contour in cv2.findContours(vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if height > y_lines[-1] - y_lines[0] - 60:
            x_lines.append(x + width / 2)
    x_lines.sort()
    if len(x_lines) != len(expected_grid_x) or any(
        abs(actual - expected) > 4 for actual, expected in zip(x_lines, expected_grid_x, strict=True)
    ):
        raise RuntimeError(f"河南投档表纵向网格变化：{x_lines}")
    return x_lines, y_lines


def group_rows(
    result, x_lines: list[float], y_lines: list[float], expected_rows: int,
    coordinate_scale: float = 1,
) -> list[list[str]]:
    column_count = len(x_lines) - 1
    grouped = [[[] for _ in range(column_count)] for _ in range(expected_rows)]
    for box, text, _confidence in result:
        center_x = sum(float(point[0]) for point in box) / 4 / coordinate_scale
        center_y = sum(float(point[1]) for point in box) / 4 / coordinate_scale
        column = bisect.bisect_right(x_lines, center_x) - 1
        row = bisect.bisect_right(y_lines, center_y) - 2
        if 0 <= row < expected_rows and 0 <= column < column_count:
            grouped[row][column].append((center_y, center_x, str(text)))
    return [["".join(item[2] for item in sorted(column)) for column in row] for row in grouped]


def ocr_cell(image, x_lines, y_lines, row: int, column: int, ocr_engine: RapidOCR) -> str:
    crop = image[
        int(y_lines[row + 1] + 1):int(y_lines[row + 2] - 1),
        int(x_lines[column] + 1):int(x_lines[column + 1] - 1),
    ]
    prepared = cv2.resize(crop, None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC)
    prepared = cv2.threshold(cv2.cvtColor(prepared, cv2.COLOR_BGR2GRAY), 180, 255, cv2.THRESH_BINARY)[1]
    result, _ = ocr_engine(prepared)
    if not result:
        return ""
    return "".join(str(item[1]) for item in sorted(result, key=lambda item: sum(point[0] for point in item[0]) / 4))


def ocr_numeric_cell(
    image, x_lines, y_lines, row: int, column: int, limit: int, ocr_engine: RapidOCR,
    digits: int | None = None,
) -> str:
    crop = image[
        int(y_lines[row + 1] + 1):int(y_lines[row + 2] - 1),
        int(x_lines[column] + 1):int(x_lines[column + 1] - 1),
    ]
    candidates = []
    for scale in (2, 3, 5, 8):
        enlarged = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        direct_result, _ = ocr_engine(enlarged)
        direct_value = "".join(str(item[1]) for item in direct_result) if direct_result else ""
        direct_value = normalized(direct_value).translate(CODE_REPAIRS)
        if direct_value.isdigit() and int(direct_value) <= limit and (digits is None or len(direct_value) == digits):
            candidates.append(direct_value)
    counts = Counter(candidates)
    if counts and counts.most_common(1)[0][1] >= 2:
        return counts.most_common(1)[0][0]
    for scale in (3, 5):
        enlarged = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        for threshold in (170, 190):
            prepared = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)[1]
            result, _ = ocr_engine(prepared)
            value = "".join(str(item[1]) for item in result) if result else ""
            value = normalized(value).translate(CODE_REPAIRS)
            if value.isdigit() and int(value) <= limit and (digits is None or len(value) == digits):
                candidates.append(value)
    counts = Counter(candidates)
    if not counts:
        # Some 2018 scan cells place faint digits close to a rule. A small padded
        # crop plus polarity variants recovers those digits without weakening the
        # normal whole-page validation or introducing row-specific repairs.
        padded = image[
            max(0, int(y_lines[row + 1] - 4)):min(image.shape[0], int(y_lines[row + 2] + 4)),
            max(0, int(x_lines[column] - 4)):min(image.shape[1], int(x_lines[column + 1] + 4)),
        ]
        for scale in (1, 2, 3):
            enlarged = cv2.resize(padded, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
            variants = (
                enlarged,
                cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1],
                cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1],
            )
            for prepared in variants:
                result, _ = ocr_engine(prepared)
                value = "".join(str(item[1]) for item in result) if result else ""
                value = normalized(value).translate(CODE_REPAIRS)
                if value.isdigit() and int(value) <= limit and (digits is None or len(value) == digits):
                    candidates.append(value)
        counts = Counter(candidates)
        if not counts:
            return ""
    return counts.most_common(1)[0][0]


def parse_row(cells: list[str], source_row: int, track: str, layout: str) -> dict[str, object]:
    raw_code = normalized(cells[0]).translate(CODE_REPAIRS)
    code_matches = re.findall(r"\d{4}", raw_code)
    code = code_matches[0] if len(code_matches) == 1 else raw_code
    raw_name = normalized(cells[1])
    name_match = re.search(r"[\u4e00-\u9fff].*", raw_name)
    name = name_match.group(0) if name_match else raw_name
    if not re.fullmatch(r"\d{4}", code) or not name:
        raise RuntimeError(f"河南投档表第 {source_row} 条院校字段异常：{cells[:2]}")
    if layout == "eight_column":
        if len(cells) not in {8}:
            raise RuntimeError(f"河南投档表第 {source_row} 条列数异常：{len(cells)}")
        values = [normalized(value).translate(CODE_REPAIRS) for value in cells[2:8]]
        plan_text, admitted_text, score_text, chinese, mathematics, listening = values
        if (plan_text and not plan_text.isdigit()) or (admitted_text and not admitted_text.isdigit()):
            raise RuntimeError(f"河南投档表第 {source_row} 条计划/投档人数异常：{cells[2:4]}")
        plan_count = int(plan_text) if plan_text else None
        admitted_count = int(admitted_text) if admitted_text else None
        if not score_text:
            min_score = None
            tie_breaker = "官方原表未形成投档分"
        else:
            if not score_text.isdigit() or not 0 <= int(score_text) <= 750:
                raise RuntimeError(f"河南投档表第 {source_row} 条投档最低分异常：{cells[4]!r}")
            if not all(value.isdigit() for value in (chinese, mathematics, listening)):
                raise RuntimeError(f"河南投档表第 {source_row} 条同分项异常：{cells[5:8]}")
            min_score = int(score_text)
            tie_breaker = f"语文 {int(chinese)}，数学 {int(mathematics)}，外语听力 {int(listening)}"
    elif layout == "six_column":
        if len(cells) not in {6}:
            raise RuntimeError(f"河南投档表第 {source_row} 条列数异常：{len(cells)}")
        values = [normalized(value).translate(CODE_REPAIRS) for value in cells[2:6]]
        plan_count = None
        admitted_count = None
        score_text = values[0]
        if all(not value for value in values):
            min_score = None
            tie_breaker = "官方原表未形成投档分"
        else:
            if not score_text.isdigit() or not 0 <= int(score_text) <= 750:
                raise RuntimeError(f"河南投档表第 {source_row} 条投档最低分异常：{cells[2]!r}")
            min_score = int(score_text)
            tie_breaker = "官方原表另含语文、数学、外语听力同分项；当前结构化记录仅使用总分"
    else:
        raise RuntimeError(f"未知河南投档表布局：{layout}")
    return {
        "source_row": source_row,
        "university_code": code,
        "university_name": name,
        "major_code": track,
        "major_name": track,
        "plan_count": plan_count,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "未投档",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_text_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows = []
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    expected_headers = [normalized(value) for value in document["expected_headers"]]
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        if len(pdf) not in {len(expected_page_rows)}:
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf)}")
        for page_number, (page, expected_rows) in enumerate(zip(pdf, expected_page_rows, strict=True), start=1):
            tables = page.find_tables().tables
            if len(tables) not in {1}:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            extracted = tables[0].extract()
            if not extracted or [normalized(value) for value in extracted[0]] != expected_headers:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化")
            page_rows = extracted[1:]
            if len(page_rows) not in {expected_rows}:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页行数变化：{len(page_rows)}")
            for cells in page_rows:
                rows.append(parse_row(
                    [str(value or "") for value in cells], len(rows) + 1,
                    str(document["track"]), "eight_column",
                ))
    return rows


def parse_scanned_pdf(payload: bytes, document: dict[str, object], ocr_engine: RapidOCR) -> list[dict[str, object]]:
    rows = []
    layout = str(document.get("layout", "six_column"))
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        if len(pdf) != len(expected_page_rows):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf)}")
        for page_number, (page, expected_rows) in enumerate(zip(pdf, expected_page_rows, strict=True), start=1):
            print(f"{document['id']}: OCR page {page_number}/{len(expected_page_rows)}", flush=True)
            images = page.get_images(full=True)
            if len(images) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片数量变化：{len(images)}")
            image_payload = pdf.extract_image(images[0][0])["image"]
            image = cv2.imdecode(np.frombuffer(image_payload, np.uint8), cv2.IMREAD_COLOR)
            if tuple(image.shape[:2]) != tuple(document["expected_image_shape"]):
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片尺寸变化：{image.shape}")
            x_lines, y_lines = detect_grid(image, expected_rows, document["expected_grid_x"])
            whole_page_scale = float(document.get("ocr_scale", 2))
            enlarged = cv2.resize(
                image, None, fx=whole_page_scale, fy=whole_page_scale, interpolation=cv2.INTER_CUBIC,
            )
            result, _ = ocr_engine(enlarged)
            page_rows = group_rows(
                result or [], x_lines, y_lines, expected_rows, coordinate_scale=whole_page_scale,
            )
            for row_index, cells in enumerate(page_rows):
                code_value = normalized(cells[0]).translate(CODE_REPAIRS)
                if not re.fullmatch(r"\d{4}", code_value):
                    cells[0] = ocr_numeric_cell(image, x_lines, y_lines, row_index, 0, 9999, ocr_engine, digits=4)
                if not re.search(r"[\u4e00-\u9fff]", normalized(cells[1])):
                    cells[1] = ocr_cell(image, x_lines, y_lines, row_index, 1, ocr_engine)
                if layout == "eight_column":
                    for column_index, limit in ((2, 100000), (3, 100000)):
                        value = normalized(cells[column_index]).translate(CODE_REPAIRS)
                        if value and (not value.isdigit() or int(value) > limit):
                            cells[column_index] = ocr_numeric_cell(
                                image, x_lines, y_lines, row_index, column_index, limit, ocr_engine,
                            )
                    score_value = normalized(cells[4]).translate(CODE_REPAIRS)
                    if not score_value.isdigit() or int(score_value) > 750:
                        cells[4] = ocr_numeric_cell(image, x_lines, y_lines, row_index, 4, 750, ocr_engine)
                    score_value = normalized(cells[4]).translate(CODE_REPAIRS)
                    if score_value:
                        for column_index, limit in ((5, 150), (6, 150), (7, 30)):
                            value = normalized(cells[column_index]).translate(CODE_REPAIRS)
                            if not value.isdigit() or int(value) > limit:
                                cells[column_index] = ocr_numeric_cell(
                                    image, x_lines, y_lines, row_index, column_index, limit, ocr_engine,
                                )
                else:
                    numeric_values = [normalized(value).translate(CODE_REPAIRS) for value in cells[2:6]]
                    if not all(not value for value in numeric_values):
                        score_value = numeric_values[0]
                        if not score_value.isdigit() or int(score_value) > 750:
                            cells[2] = ocr_numeric_cell(
                                image, x_lines, y_lines, row_index, 2, 750, ocr_engine,
                            )
                rows.append(parse_row(cells, len(rows) + 1, str(document["track"]), layout))
    return rows


def parse_pdf(payload: bytes, document: dict[str, object], ocr_engine: RapidOCR) -> list[dict[str, object]]:
    if document.get("parser") == "text_table":
        rows = parse_text_pdf(payload, document)
    else:
        rows = parse_scanned_pdf(payload, document, ocr_engine)
    if len(rows) != int(document["expected_row_count"]):
        raise RuntimeError(f"{document['filename']} 有效行数变化：{len(rows)}")
    actual_unfiled_count = sum(row["min_score"] is None for row in rows)
    if actual_unfiled_count != int(document["expected_unfiled_count"]):
        raise RuntimeError(
            f"{document['filename']} 未投档记录数量变化："
            f"{actual_unfiled_count} / {document['expected_unfiled_count']}"
        )
    return rows


def load_verified_existing_rows(
    database: Path, document: dict[str, object], digest: str,
) -> list[dict[str, object]] | None:
    if not database.exists():
        return None
    with sqlite3.connect(database) as db:
        source = db.execute(
            "SELECT file_sha256, row_count FROM admission_source_documents WHERE id = ?",
            (document["id"],),
        ).fetchone()
        expected_count = int(document["expected_row_count"])
        if source != (digest, expected_count):
            return None
        records = db.execute(
            """
            SELECT source_row, university_code, university_name, major_code, major_name,
                   plan_count, admitted_count, min_score, min_score_text, min_rank,
                   min_rank_text, tie_breaker
            FROM admission_historical_results
            WHERE source_document_id = ?
            ORDER BY source_row
            """,
            (document["id"],),
        ).fetchall()
    if len(records) != expected_count or [record[0] for record in records] != list(range(1, expected_count + 1)):
        return None
    rows = [
        {
            "source_row": record[0], "university_code": record[1], "university_name": record[2],
            "major_code": record[3], "major_name": record[4], "plan_count": record[5],
            "admitted_count": record[6], "min_score": record[7], "min_score_text": record[8],
            "min_rank": record[9], "min_rank_text": record[10], "tie_breaker": record[11],
        }
        for record in records
    ]
    if sum(row["min_score"] is None for row in rows) != int(document["expected_unfiled_count"]):
        return None
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    SQLiteRepository(args.database)
    ocr_engine = RapidOCR()
    staged = []
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for document in manifest["documents"]:
            payload, digest, size = fetch_verified_document(client, document, args.download_dir, not args.no_download)
            rows = load_verified_existing_rows(args.database, document, digest)
            if rows is None:
                rows = parse_pdf(payload, document, ocr_engine)
            else:
                print(f"{document['id']}: reused {len(rows)} hash-matched rows", flush=True)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Henan rows into {args.database}")


if __name__ == "__main__":
    main()
