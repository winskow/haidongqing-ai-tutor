"""Download, OCR, verify and import Sichuan official 2024 first-batch filing lines."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urljoin

import cv2
import httpx
from rapidocr_onnxruntime import RapidOCR

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import replace_documents  # noqa: E402

MANIFEST_PATH = API_ROOT / "data_sources" / "sichuan.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "sichuan"
USER_AGENT = "HaidongqingAdmissionsData/0.44 (+official-source-verification)"
IMAGE_PATTERN = re.compile(r'src="(?P<path>\.\./\.\./Upload/image/20240721/[^\"]+\.jpg)"')
CODE_REPAIRS = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "B": "8"})


def normalized(value: object) -> str:
    return "".join(str(value or "").replace("（", "(").replace("）", ")").split())


def detect_grid(image, expected_rows: int, expected_grid_x: list[int]) -> tuple[list[float], list[float]]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)[1]
    horizontal = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (200, 1)),
    )
    y_lines = []
    for contour in cv2.findContours(horizontal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if width > image.shape[1] * 0.7:
            y_lines.append(y + height / 2)
    y_lines.sort()
    if len(y_lines) != expected_rows + 3:
        raise RuntimeError(f"四川投档表横线/行数变化：{len(y_lines)} / {expected_rows}")

    vertical = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 100)),
    )
    x_lines = []
    for contour in cv2.findContours(vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if height > y_lines[-1] - y_lines[0] - 80:
            x_lines.append(x + width / 2)
    x_lines.sort()
    if len(x_lines) != len(expected_grid_x) or any(
        abs(actual - expected) > 5 for actual, expected in zip(x_lines, expected_grid_x, strict=True)
    ):
        raise RuntimeError(f"四川投档表纵向网格变化：{x_lines}")
    return x_lines, y_lines


def group_ocr_rows(result, x_lines: list[float], y_lines: list[float], expected_rows: int) -> list[list[str]]:
    grouped = [[[] for _ in range(7)] for _ in range(expected_rows)]
    for box, text, _confidence in result:
        center_x = sum(float(point[0]) for point in box) / 4
        center_y = sum(float(point[1]) for point in box) / 4
        column = bisect.bisect_right(x_lines, center_x) - 1
        row = bisect.bisect_right(y_lines, center_y) - 2
        if 0 <= row < expected_rows and 0 <= column < 7:
            grouped[row][column].append((center_y, center_x, str(text)))
    return [["".join(item[2] for item in sorted(column)) for column in row] for row in grouped]


def ocr_cell(image, x_lines: list[float], y_lines: list[float], row: int, column: int, ocr_engine: RapidOCR) -> str:
    crop = image[
        int(y_lines[row + 1] + 2):int(y_lines[row + 2] - 2),
        int(x_lines[column] + 2):int(x_lines[column + 1] - 2),
    ]
    prepared = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    prepared = cv2.threshold(
        cv2.cvtColor(prepared, cv2.COLOR_BGR2GRAY), 180, 255, cv2.THRESH_BINARY,
    )[1]
    result, _ = ocr_engine(prepared)
    if not result:
        return ""
    return "".join(
        str(item[1]) for item in sorted(
            result, key=lambda item: sum(float(point[0]) for point in item[0]) / 4,
        )
    )


def parse_row(cells: list[str], source_row: int, track: str) -> dict[str, object]:
    if len(cells) != 7:
        raise RuntimeError(f"四川投档表第 {source_row} 条列数变化：{cells}")
    code = normalized(cells[0]).translate(CODE_REPAIRS)
    name = normalized(cells[1])
    score_text = normalized(cells[2]).translate(CODE_REPAIRS)
    tie_values = [normalized(value).translate(CODE_REPAIRS) for value in cells[3:6]]
    remark = normalized(cells[6])
    if not re.fullmatch(r"\d{4}", code) or not name:
        raise RuntimeError(f"四川投档表第 {source_row} 条院校字段异常：{cells[:2]}")
    if not score_text.isdigit() or not 0 <= int(score_text) <= 750:
        raise RuntimeError(f"四川投档表第 {source_row} 条调档线异常：{cells[2]!r}")
    if all(not value for value in tie_values):
        tie_numbers = []
    elif any(not value.isdigit() for value in tie_values):
        raise RuntimeError(f"四川投档表第 {source_row} 条同分排序项异常：{cells[3:6]}")
    else:
        tie_numbers = [int(value) for value in tie_values]
    if tie_numbers and (not 0 <= tie_numbers[0] <= 150 or not 0 <= tie_numbers[1] <= 300 or not 0 <= tie_numbers[2] <= 150):
        raise RuntimeError(f"四川投档表第 {source_row} 条同分排序项越界：{tie_numbers}")
    tie_breaker = (
        f"语文{tie_numbers[0]}，{'文综' if track == '文科' else '理综'}{tie_numbers[1]}，数学{tie_numbers[2]}"
        if tie_numbers else "同分排序项未公布"
    )
    if remark:
        tie_breaker += f"；官方备注：{remark}"
    return {
        "source_row": source_row,
        "university_code": code,
        "university_name": name,
        "major_code": track,
        "major_name": track,
        "plan_count": None,
        "admitted_count": None,
        "min_score": int(score_text),
        "min_score_text": None,
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": tie_breaker,
    }


def parse_image(payload: bytes, image_index: int, document: dict[str, object], ocr_engine: RapidOCR) -> list[dict[str, object]]:
    image = cv2.imdecode(__import__("numpy").frombuffer(payload, dtype="uint8"), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"四川投档表第 {image_index} 张图片无法解码")
    if image.shape[1] != int(document["expected_image_width"]) or image.shape[0] not in document["expected_image_heights"]:
        raise RuntimeError(f"四川投档表第 {image_index} 张图片尺寸变化：{image.shape[1]}x{image.shape[0]}")
    expected_rows = int(document["expected_page_rows"][image_index - 1])
    x_lines, y_lines = detect_grid(image, expected_rows, document["expected_grid_x"])
    result, _ = ocr_engine(image)
    if not result:
        raise RuntimeError(f"四川投档表第 {image_index} 张图片 OCR 无结果")
    track = "文科" if image_index <= int(document["history_image_count"]) else "理科"
    rows = group_ocr_rows(result, x_lines, y_lines, expected_rows)
    for row_index, cells in enumerate(rows):
        for column_index in range(6):
            if not cells[column_index]:
                cells[column_index] = ocr_cell(
                    image, x_lines, y_lines, row_index, column_index, ocr_engine,
                )
    offset = sum(int(value) for value in document["expected_page_rows"][: image_index - 1])
    return [parse_row(cells, offset + index + 1, track) for index, cells in enumerate(rows)]


def fetch_and_parse(client: httpx.Client, document: dict[str, object], download_dir: Path, download: bool):
    page_path = download_dir / "2024-undergraduate-first-batch.html"
    if download or not page_path.exists():
        response = client.get(str(document["page_url"]))
        response.raise_for_status()
        page_path.write_bytes(response.content)
    page_payload = page_path.read_bytes()
    page_digest = hashlib.sha256(page_payload).hexdigest()
    if page_digest != document["expected_page_sha256"]:
        raise RuntimeError(f"四川投档表官方页面 SHA-256 变化：{page_digest}")
    page_html = page_payload.decode("utf-8")
    image_urls = [urljoin(str(document["page_url"]), match.group("path")) for match in IMAGE_PATTERN.finditer(page_html)]
    if len(image_urls) != int(document["expected_image_count"]):
        raise RuntimeError(f"四川投档表图片数量变化：{len(image_urls)}")

    ocr_engine = RapidOCR()
    rows = []
    payloads = []
    for index, (url, expected_hash) in enumerate(zip(image_urls, document["expected_image_sha256"], strict=True), start=1):
        image_path = download_dir / f"2024-{index:02d}.jpg"
        if download or not image_path.exists():
            response = client.get(url)
            response.raise_for_status()
            image_path.write_bytes(response.content)
        payload = image_path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != expected_hash:
            raise RuntimeError(f"四川投档表第 {index} 张图片 SHA-256 变化：{digest}")
        payloads.append(payload)
        rows.extend(parse_image(payload, index, document, ocr_engine))
    expected = int(document["expected_row_count"])
    if len(rows) != expected:
        raise RuntimeError(f"四川投档表有效行数变化：预期 {expected}，实际 {len(rows)}")
    combined = hashlib.sha256(page_payload + b"".join(payloads)).hexdigest()
    if combined != document["expected_combined_sha256"]:
        raise RuntimeError(f"四川投档表组合 SHA-256 变化：{combined}")
    return rows, combined, len(page_payload) + sum(map(len, payloads))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    args.download_dir.mkdir(parents=True, exist_ok=True)
    document = manifest["documents"][0]
    with httpx.Client(timeout=180, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        rows, digest, size = fetch_and_parse(client, document, args.download_dir, not args.no_download)
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, [(document, digest, size, rows)])
        db.commit()
    print(f"Imported {len(rows)} official Sichuan rows into {args.database}; sha256={digest}")


if __name__ == "__main__":
    main()
