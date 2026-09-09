"""Download, OCR, verify and import Henan official 2021 first-batch filing lines."""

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
USER_AGENT = "HaidongqingAdmissionsData/0.44 (+official-source-verification)"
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
    grouped = [[[] for _ in range(6)] for _ in range(expected_rows)]
    for box, text, _confidence in result:
        center_x = sum(float(point[0]) for point in box) / 4 / coordinate_scale
        center_y = sum(float(point[1]) for point in box) / 4 / coordinate_scale
        column = bisect.bisect_right(x_lines, center_x) - 1
        row = bisect.bisect_right(y_lines, center_y) - 2
        if 0 <= row < expected_rows and 0 <= column < 6:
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


def ocr_numeric_cell(image, x_lines, y_lines, row: int, column: int, limit: int, ocr_engine: RapidOCR) -> str:
    crop = image[
        int(y_lines[row + 1] + 1):int(y_lines[row + 2] - 1),
        int(x_lines[column] + 1):int(x_lines[column + 1] - 1),
    ]
    candidates = []
    for scale in (3, 4, 5):
        enlarged = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        for threshold in (150, 160, 170, 180, 190, 200):
            prepared = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)[1]
            result, _ = ocr_engine(prepared)
            value = "".join(str(item[1]) for item in result) if result else ""
            value = normalized(value).translate(CODE_REPAIRS)
            if value.isdigit() and int(value) <= limit:
                candidates.append(value)
    counts = Counter(candidates)
    if not counts or counts.most_common(1)[0][1] < 2:
        return ""
    return counts.most_common(1)[0][0]


def parse_row(cells: list[str], source_row: int, track: str) -> dict[str, object]:
    raw_code = normalized(cells[0]).translate(CODE_REPAIRS)
    code_matches = re.findall(r"\d{4}", raw_code)
    code = code_matches[0] if len(code_matches) == 1 else raw_code
    raw_name = normalized(cells[1])
    name_match = re.search(r"[\u4e00-\u9fff].*", raw_name)
    name = name_match.group(0) if name_match else raw_name
    values = [normalized(value).translate(CODE_REPAIRS) for value in cells[2:6]]
    if not re.fullmatch(r"\d{4}", code) or not name:
        raise RuntimeError(f"河南投档表第 {source_row} 条院校字段异常：{cells[:2]}")
    score_text = values[0]
    if all(not value for value in values):
        min_score = None
        tie_breaker = "官方原表未形成投档分"
    else:
        if not score_text.isdigit() or not 0 <= int(score_text) <= 750:
            raise RuntimeError(f"河南投档表第 {source_row} 条投档最低分异常：{cells[2]!r}")
        min_score = int(score_text)
        tie_breaker = "官方原表另含语文、数学、外语听力同分项；当前结构化记录仅使用总分"
    return {
        "source_row": source_row,
        "university_code": code,
        "university_name": name,
        "major_code": track,
        "major_name": track,
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "未投档",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_pdf(payload: bytes, document: dict[str, object], ocr_engine: RapidOCR) -> list[dict[str, object]]:
    rows = []
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        if len(pdf) != len(expected_page_rows):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf)}")
        for page_number, (page, expected_rows) in enumerate(zip(pdf, expected_page_rows, strict=True), start=1):
            images = page.get_images(full=True)
            if len(images) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片数量变化：{len(images)}")
            image_payload = pdf.extract_image(images[0][0])["image"]
            image = cv2.imdecode(np.frombuffer(image_payload, np.uint8), cv2.IMREAD_COLOR)
            if tuple(image.shape[:2]) != tuple(document["expected_image_shape"]):
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片尺寸变化：{image.shape}")
            x_lines, y_lines = detect_grid(image, expected_rows, document["expected_grid_x"])
            enlarged = cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            result, _ = ocr_engine(enlarged)
            page_rows = group_rows(result or [], x_lines, y_lines, expected_rows, coordinate_scale=2)
            for row_index, cells in enumerate(page_rows):
                for column_index in range(2):
                    if not cells[column_index]:
                        cells[column_index] = ocr_cell(image, x_lines, y_lines, row_index, column_index, ocr_engine)
                numeric_values = [normalized(value).translate(CODE_REPAIRS) for value in cells[2:6]]
                if not all(not value for value in numeric_values):
                    score_value = numeric_values[0]
                    if not score_value.isdigit() or int(score_value) > 750:
                        cells[2] = ocr_numeric_cell(
                            image, x_lines, y_lines, row_index, 2, 750, ocr_engine,
                        )
                rows.append(parse_row(cells, len(rows) + 1, str(document["track"])))
    if len(rows) != int(document["expected_row_count"]):
        raise RuntimeError(f"{document['filename']} 有效行数变化：{len(rows)}")
    if sum(row["min_score"] is None for row in rows) != int(document["expected_unfiled_count"]):
        raise RuntimeError(f"{document['filename']} 未投档记录数量变化")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    ocr_engine = RapidOCR()
    staged = []
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for document in manifest["documents"]:
            payload, digest, size = fetch_verified_document(client, document, args.download_dir, not args.no_download)
            rows = parse_pdf(payload, document, ocr_engine)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Henan rows into {args.database}")


if __name__ == "__main__":
    main()
