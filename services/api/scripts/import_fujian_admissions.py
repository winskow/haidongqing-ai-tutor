"""Download, OCR, verify and import Fujian official 2026 undergraduate filing tables."""

from __future__ import annotations

import argparse
import bisect
from collections import Counter
import hashlib
import io
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    fetch_verified_document,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "fujian.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "fujian"
USER_AGENT = "HaidongqingAdmissionsData/0.38 (+official-source-verification)"
TRACK_LABELS = {"历史科目组": "历史类", "物理科目组": "物理类"}
GROUP_REQUIREMENTS = {
    "不限选考科目": "999",
    "选考化学": "500",
    "选考生物学": "600",
    "选考思想政治": "700",
    "选考地理": "900",
}
SUBJECT_NAMES = {"化学", "生物学", "思想政治", "地理"}
WATERMARK_SUFFIXES = ("福建省教育考试院", "省教育考试院", "教育考试院", "考试院", "教育")
CODE_REPAIRS = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", "B": "8"})


def extract_verified_pdf(payload: bytes, document: dict[str, object]) -> bytes:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files = [item for item in archive.infolist() if not item.is_dir()]
        if len(files) != 1:
            raise RuntimeError(f"{document['filename']} 文件数量变化：{len(files)}")
        item = files[0]
        if item.filename != document["expected_pdf_filename"]:
            raise RuntimeError(f"{document['filename']} 内部PDF名称变化：{item.filename!r}")
        if item.file_size != int(document["expected_pdf_size"]) or item.CRC != int(document["expected_pdf_crc32"]):
            raise RuntimeError(f"{document['filename']} 内部PDF尺寸或CRC变化")
        pdf_payload = archive.read(item)
    digest = hashlib.sha256(pdf_payload).hexdigest()
    if digest != document["expected_pdf_sha256"]:
        raise RuntimeError(f"{document['filename']} 内部PDF SHA-256变化：{digest}")
    return pdf_payload


def find_grid(image: np.ndarray, document: dict[str, object], page_number: int) -> tuple[list[float], list[float]]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    binary = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY_INV)[1]
    horizontal = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (80, 1)),
    )
    y_lines = []
    for contour in cv2.findContours(horizontal, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if width > image.shape[1] * 0.7:
            y_lines.append(y + height / 2)
    y_lines.sort()
    expected_rows = int(document["expected_page_rows"][page_number - 1])
    if len(y_lines) != expected_rows + 2:
        raise RuntimeError(
            f"{document['filename']} 第 {page_number} 页横线/行数变化：{len(y_lines)} / {expected_rows}"
        )

    vertical = cv2.morphologyEx(
        binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 80)),
    )
    x_lines = []
    table_height = y_lines[-1] - y_lines[0]
    for contour in cv2.findContours(vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if height > table_height * 0.8:
            x_lines.append(x + width / 2)
    x_lines.sort()
    expected_x = [float(value) for value in document["expected_grid_x"]]
    if len(x_lines) != len(expected_x) or any(abs(actual - expected) > 7 for actual, expected in zip(x_lines, expected_x, strict=True)):
        raise RuntimeError(f"{document['filename']} 第 {page_number} 页纵向表格结构变化：{x_lines}")
    return x_lines, y_lines


def normalized(value: str) -> str:
    return re.sub(r"\s+", "", value).replace("(", "（").replace(")", "）")


def digits_with_repairs(value: str) -> str:
    return normalized(value).translate(CODE_REPAIRS)


def without_watermark_suffix(value: str) -> str:
    cleaned = value
    for suffix in WATERMARK_SUFFIXES:
        if cleaned.endswith(suffix):
            cleaned = cleaned.removesuffix(suffix)
            break
    return cleaned


def score_ocr_consensus(primary: str, cell_candidates: list[str]) -> str | None:
    def score_value(value: str) -> str | None:
        match = re.search(r"\d{3}", digits_with_repairs(value))
        return match.group(0) if match else None

    cell_scores = [value for candidate in cell_candidates if (value := score_value(candidate))]
    cell_consensus = next(
        (value for value in cell_scores if cell_scores.count(value) >= 2), None,
    )
    if cell_consensus is not None:
        return cell_consensus
    primary_score = score_value(primary)
    all_scores = ([primary_score] if primary_score else []) + cell_scores
    return next((value for value in all_scores if all_scores.count(value) >= 2), None)


def parse_ocr_cells(
    cells: list[str], source_row: int, document: dict[str, object],
    inherited_code: str = "", inherited_name: str = "",
) -> dict[str, object]:
    if len(cells) != 7:
        raise RuntimeError(f"福建投档表第 {source_row} 条列数变化：{cells}")
    raw_batch = normalized(cells[0])
    batch = raw_batch
    raw_track = normalized(cells[1])
    track = raw_track
    if batch not in {"普通类本科批", "普通类", "本科批"}:
        raise RuntimeError(f"福建投档表第 {source_row} 条批次异常：{batch!r}")
    batch = "普通类本科批"
    expected_track = str(document["track"])
    track_prefix = expected_track.removesuffix("科目组")
    track_suffix = expected_track[1:]
    if (
        track not in {expected_track, track_prefix, "科目组"}
        and not (track.startswith(track_prefix) and track.endswith("组") and len(track) <= 5)
        and not (track.endswith(track_suffix) and len(track) <= len(expected_track))
    ):
        raise RuntimeError(f"福建投档表第 {source_row} 条科类异常：{track!r}")
    track = expected_track

    raw_code_and_name = normalized(cells[2]) + normalized(cells[3])
    code_and_name = digits_with_repairs(cells[2]) + normalized(cells[3])
    code_match = re.search(r"(\d{4})[^\u4e00-\u9fff]*([\u4e00-\u9fff].+)", code_and_name)
    code_inherited = False
    name_inherited = False
    if code_match is not None:
        university_code, university_name = code_match.groups()
    else:
        code_only_match = re.search(r"\d{4}", code_and_name)
        name_match = re.search(r"[\u4e00-\u9fff].*", code_and_name)
        university_name = name_match.group(0) if name_match else ""
        university_name = re.sub(r"[A-Za-z0-9|.:]+$", "", university_name)
        if code_only_match and code_only_match.group(0) == inherited_code and inherited_name and not university_name:
            university_code = inherited_code
            university_name = inherited_name
            name_inherited = True
        elif not code_only_match and inherited_code and university_name == inherited_name:
            university_code = inherited_code
            code_inherited = True
        else:
            raise RuntimeError(f"福建投档表第 {source_row} 条院校字段异常：{code_and_name!r}")
    cleaned_university_name = re.sub(r"[A-Za-z0-9|.:]+$", "", university_name)
    name_suffix_repaired = cleaned_university_name != university_name
    university_name = cleaned_university_name

    group_text = digits_with_repairs(cells[4])
    group_match = re.search(r"(\d{3})(.+)", group_text)
    if group_match is None:
        detected_group_code = ""
        group_name = re.sub(r"^\d+", "", group_text)
    else:
        detected_group_code, group_name = group_match.groups()
        group_name = re.sub(r"^\d+", "", group_name)
    if group_name.endswith("思想政"):
        group_name += "治"
    expected_group_code = GROUP_REQUIREMENTS.get(group_name)
    if expected_group_code is None:
        required_subjects = group_name.removeprefix("选考").split("且")
        if len(required_subjects) < 2 or not set(required_subjects).issubset(SUBJECT_NAMES):
            raise RuntimeError(f"福建投档表第 {source_row} 条选科要求异常：{group_name!r}")
    group_code = expected_group_code or detected_group_code
    if not group_code:
        raise RuntimeError(f"福建投档表第 {source_row} 条专业组异常：{group_text!r}")

    raw_score_text = normalized(cells[5])
    score_text = digits_with_repairs(cells[5])
    score_match = re.search(r"\d{3}", score_text)
    min_score = int(score_match.group(0)) if score_match else None
    if min_score is not None and not 0 <= min_score <= 750:
        raise RuntimeError(f"福建投档表第 {source_row} 条投档最低分越界：{min_score}")
    if min_score is None and score_text not in {"", "-", "—"}:
        raise RuntimeError(f"福建投档表第 {source_row} 条投档最低分异常：{score_text!r}")
    remark = normalized(cells[6])
    track_label = TRACK_LABELS[track]
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track_label}·{group_code} {group_name}",
        "plan_count": None,
        "admitted_count": None,
        "min_score": min_score,
        "min_score_text": None if min_score is not None else "未投档",
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": f"官方备注：{remark}" if remark else None,
        "ocr_code_inherited": code_inherited,
        "ocr_name_inherited": name_inherited,
        "ocr_group_code_repaired": group_code != detected_group_code,
        "ocr_track_repaired": raw_track != track,
        "ocr_batch_repaired": raw_batch != batch,
        "ocr_code_digit_repaired": raw_code_and_name != code_and_name,
        "ocr_name_suffix_repaired": name_suffix_repaired,
        "ocr_score_digit_repaired": raw_score_text != score_text,
    }


def group_ocr_cells(
    result: list[list[Any]], x_lines: list[float], y_lines: list[float],
) -> list[list[str]]:
    grouped: list[list[list[tuple[float, float, str]]]] = [
        [[] for _ in range(len(x_lines) - 1)] for _ in range(len(y_lines) - 2)
    ]
    for box, text, _confidence in result:
        center_x = sum(float(point[0]) for point in box) / 4
        center_y = sum(float(point[1]) for point in box) / 4
        column = bisect.bisect_right(x_lines, center_x) - 1
        row = bisect.bisect_right(y_lines, center_y) - 2
        if 0 <= row < len(grouped) and 0 <= column < len(grouped[row]):
            grouped[row][column].append((center_y, center_x, str(text)))
    cells = []
    for row in grouped:
        cells.append([
            "".join(
                item[2]
                for item in sorted(
                    column,
                    key=(lambda item: (item[0], item[1])) if index < 2 else (lambda item: (item[1], item[0])),
                )
            )
            for index, column in enumerate(row)
        ])
    return cells


def ocr_single_cell(
    image: np.ndarray, x_lines: list[float], y_lines: list[float],
    row_index: int, column_index: int, ocr_engine: RapidOCR,
    variant: str = "cubic4",
) -> str:
    crop = image[
        int(y_lines[row_index + 1] + 3):int(y_lines[row_index + 2] - 3),
        int(x_lines[column_index] + 2):int(x_lines[column_index + 1] - 2),
    ]
    if variant == "raw":
        prepared = crop
    elif variant == "linear3":
        prepared = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_LINEAR)
    elif variant == "otsu4":
        enlarged = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        prepared = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    elif variant == "threshold170":
        enlarged = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)
        prepared = cv2.threshold(gray, 170, 255, cv2.THRESH_BINARY)[1]
    elif variant == "cubic4":
        prepared = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    else:
        raise ValueError(f"未知单元格OCR变体：{variant}")
    result, _ = ocr_engine(prepared)
    if not result:
        return ""
    return "".join(
        str(item[1])
        for item in sorted(
            result,
            key=lambda item: sum(float(point[0]) for point in item[0]) / 4,
        )
    )


def parse_pdf(
    pdf_payload: bytes, document: dict[str, object], ocr_engine: RapidOCR,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    inherited_code = ""
    inherited_name = ""
    original_inherited_code = ""
    original_inherited_name = ""
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    with pymupdf.open(stream=pdf_payload, filetype="pdf") as pdf:
        if len(pdf) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf)}")
        if len(expected_page_rows) != len(pdf) or sum(expected_page_rows) != int(document["expected_row_count"]):
            raise RuntimeError(f"{document['filename']} 页行数清单异常")
        for page_number, page in enumerate(pdf, start=1):
            images = page.get_images(full=True)
            if len(images) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片数量变化：{len(images)}")
            image_data = pdf.extract_image(images[0][0])
            image = cv2.imdecode(np.frombuffer(image_data["image"], np.uint8), cv2.IMREAD_COLOR)
            if image is None or image.shape[:2] != (
                int(document["expected_image_height"]), int(document["expected_image_width"]),
            ):
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页图片尺寸变化")
            x_lines, y_lines = find_grid(image, document, page_number)
            original_result, _ = ocr_engine(image)
            if not original_result:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页原图OCR结果为空")
            original_cells = group_ocr_cells(original_result, x_lines, y_lines)
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            channel_spread = image.max(axis=2).astype(np.int16) - image.min(axis=2).astype(np.int16)
            watermark_mask = (
                (channel_spread > int(document["expected_watermark_color_spread"]))
                & (gray > int(document["expected_watermark_min_gray"]))
            )
            ocr_image = image.copy()
            ocr_image[watermark_mask] = 255
            result, _ = ocr_engine(ocr_image)
            if not result:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页OCR结果为空")
            page_cells = group_ocr_cells(result, x_lines, y_lines)
            if len(page_cells) != expected_page_rows[page_number - 1]:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页OCR行数变化")
            for row_index, cells in enumerate(page_cells):
                name_original_fallback = False
                cells[:2] = original_cells[row_index][:2]
                cells[2] = original_cells[row_index][2]
                cells[4] = original_cells[row_index][4]
                cells[6] = original_cells[row_index][6]
                code_and_name = digits_with_repairs(cells[2]) + normalized(cells[3])
                if re.search(r"\d{4}", code_and_name) is None:
                    cells[2] = ocr_single_cell(image, x_lines, y_lines, row_index, 2, ocr_engine)
                if re.search(r"[\u4e00-\u9fff]", normalized(cells[3])) is None:
                    cells[3] = ocr_single_cell(image, x_lines, y_lines, row_index, 3, ocr_engine)
                group_cell = digits_with_repairs(cells[4])
                group_match = re.search(r"\d{3}(.+)", group_cell)
                group_name = re.sub(r"^\d+", "", group_match.group(1)) if group_match else ""
                detected_group_code = group_cell[:3] if group_match else ""
                fixed_group_code = GROUP_REQUIREMENTS.get(group_name)
                combined_name = group_name + "治" if group_name.endswith("思想政") else group_name
                combined_subjects = combined_name.removeprefix("选考").split("且")
                valid_combined = (
                    len(combined_subjects) >= 2
                    and set(combined_subjects).issubset(SUBJECT_NAMES)
                )
                if (
                    (group_name not in GROUP_REQUIREMENTS and not valid_combined)
                    or (fixed_group_code is not None and detected_group_code != fixed_group_code)
                ):
                    cells[4] = ocr_single_cell(image, x_lines, y_lines, row_index, 4, ocr_engine)
                secondary_score = ocr_single_cell(image, x_lines, y_lines, row_index, 5, ocr_engine)
                primary_score_match = re.search(r"\d{3}", digits_with_repairs(cells[5]))
                secondary_score_match = re.search(r"\d{3}", digits_with_repairs(secondary_score))
                primary_score = primary_score_match.group(0) if primary_score_match else None
                secondary_score_value = secondary_score_match.group(0) if secondary_score_match else None
                score_conflict_repaired = False
                needs_score_consensus = (
                    primary_score != secondary_score_value
                    or (
                        primary_score is None
                        and normalized(cells[5]) not in {"", "-", "—"}
                    )
                )
                if needs_score_consensus:
                    raw_score = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 5, ocr_engine, variant="raw",
                    )
                    otsu_score = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 5, ocr_engine, variant="otsu4",
                    )
                    linear_score = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 5, ocr_engine, variant="linear3",
                    )
                    threshold_score = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 5, ocr_engine, variant="threshold170",
                    )
                    consensus = score_ocr_consensus(
                        cells[5], [
                            secondary_score, raw_score, otsu_score, linear_score, threshold_score,
                        ],
                    )
                    if consensus is None:
                        raise RuntimeError(
                            f"{document['filename']} 第 {len(rows) + 2} 条投档最低分OCR无法形成多数："
                            f"整页={cells[5]!r}，单元格={secondary_score!r}/{raw_score!r}/"
                            f"{otsu_score!r}/{linear_score!r}/{threshold_score!r}"
                        )
                    cells[5] = consensus
                    score_conflict_repaired = primary_score != consensus
                elif secondary_score_value is not None:
                    cells[5] = secondary_score
                source_row = len(rows) + 2
                original_identity_cells = cells.copy()
                original_identity_cells[2] = original_cells[row_index][2]
                original_identity_cells[3] = original_cells[row_index][3]
                original_code_and_name = (
                    digits_with_repairs(original_identity_cells[2])
                    + normalized(original_identity_cells[3])
                )
                if re.search(r"\d{4}", original_code_and_name) is None:
                    original_identity_cells[2] = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 2, ocr_engine,
                    )
                if re.search(
                    r"[\u4e00-\u9fff]", normalized(original_identity_cells[3]),
                ) is None:
                    original_identity_cells[3] = ocr_single_cell(
                        image, x_lines, y_lines, row_index, 3, ocr_engine,
                    )
                original_identity = parse_ocr_cells(
                    original_identity_cells,
                    source_row,
                    document,
                    original_inherited_code,
                    original_inherited_name,
                )
                original_inherited_code = str(original_identity["university_code"])
                original_inherited_name = str(original_identity["university_name"])
                cells[2] = original_inherited_code
                if re.search(r"[\u4e00-\u9fff]", normalized(cells[3])) is None:
                    cells[3] = without_watermark_suffix(original_inherited_name)
                    name_original_fallback = True
                row = parse_ocr_cells(cells, source_row, document, inherited_code, inherited_name)
                row["ocr_original_university_name"] = without_watermark_suffix(
                    original_inherited_name,
                )
                row["ocr_name_original_fallback"] = name_original_fallback
                row["ocr_score_conflict_repaired"] = score_conflict_repaired
                rows.append(row)
                inherited_code = str(row["university_code"])
                inherited_name = str(row["university_name"])
            print(
                f"{document['id']}: page {page_number}/{len(pdf)}, rows={len(rows)}",
                flush=True,
            )
    keys = [(row["university_code"], row["major_code"]) for row in rows]
    if len(keys) != len(set(keys)):
        duplicate_keys = sorted({key for key in keys if keys.count(key) > 1})
        duplicate_rows = [
            (row["source_row"], row["university_code"], row["university_name"], row["major_code"])
            for row in rows
            if (row["university_code"], row["major_code"]) in duplicate_keys
        ]
        raise RuntimeError(
            f"{document['filename']} 院校专业组组合出现重复：{duplicate_rows[:10]}"
        )
    rows_by_university: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        rows_by_university.setdefault(str(row["university_code"]), []).append(row)
    name_overrides = {
        str(code): str(name)
        for code, name in dict(document.get("expected_name_overrides", {})).items()
    }
    used_name_overrides: set[str] = set()
    for university_code, university_rows in rows_by_university.items():
        clean_names = Counter(str(row["university_name"]) for row in university_rows)
        if len(clean_names) == 1:
            canonical_name = next(iter(clean_names))
        else:
            original_names = Counter(
                str(row["ocr_original_university_name"]) for row in university_rows
            )
            combined_names = clean_names + original_names
            top_count = max(combined_names.values())
            candidates = [name for name, count in combined_names.items() if count == top_count]
            if len(candidates) > 1:
                top_original_count = max(original_names.get(name, 0) for name in candidates)
                candidates = [
                    name for name in candidates
                    if original_names.get(name, 0) == top_original_count
                ]
            override = name_overrides.get(university_code)
            if len(candidates) != 1 and override in combined_names:
                canonical_name = override
                used_name_overrides.add(university_code)
            elif len(candidates) != 1:
                raise RuntimeError(
                    f"{document['filename']} 院校名称无法形成唯一结论："
                    f"{university_code} {dict(clean_names)} / {dict(original_names)}"
                )
            else:
                canonical_name = candidates[0]
        for row in university_rows:
            row["ocr_name_canonicalized"] = row["university_name"] != canonical_name
            row["university_name"] = canonical_name
    if used_name_overrides != set(name_overrides):
        raise RuntimeError(
            f"{document['filename']} 院校名称人工复核项变化："
            f"{used_name_overrides} / {set(name_overrides)}"
        )
    repair_fields = {
        "code_inherited": "ocr_code_inherited",
        "name_inherited": "ocr_name_inherited",
        "name_canonicalized": "ocr_name_canonicalized",
        "name_original_fallback": "ocr_name_original_fallback",
        "group_code": "ocr_group_code_repaired",
        "track": "ocr_track_repaired",
        "batch": "ocr_batch_repaired",
        "code_digit": "ocr_code_digit_repaired",
        "name_suffix": "ocr_name_suffix_repaired",
        "score_digit": "ocr_score_digit_repaired",
        "score_conflict": "ocr_score_conflict_repaired",
    }
    repair_counts = {
        name: sum(bool(row[field]) for row in rows)
        for name, field in repair_fields.items()
    }
    expected_repairs = {
        str(name): int(count)
        for name, count in dict(document["expected_ocr_repairs"]).items()
    }
    if repair_counts != expected_repairs:
        raise RuntimeError(
            f"{document['filename']} OCR修复计数变化：{repair_counts} / {expected_repairs}"
        )
    print(
        f"{document['id']}: OCR repairs="
        + ", ".join(f"{name.replace('_', '-')} {count}" for name, count in repair_counts.items()),
        flush=True,
    )
    validate_row_count(document, rows)
    for row in rows:
        row.pop("ocr_original_university_name")
        for field in repair_fields.values():
            row.pop(field)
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
    ocr_engine = RapidOCR()
    with httpx.Client(timeout=300, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for document in manifest["documents"]:
            payload, digest, size = fetch_verified_document(
                client, document, args.download_dir, not args.no_download,
            )
            pdf_payload = extract_verified_pdf(payload, document)
            rows = parse_pdf(pdf_payload, document, ocr_engine)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...", flush=True)
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Fujian rows into {args.database}")


if __name__ == "__main__":
    main()
