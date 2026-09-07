"""Download, verify and import Yunnan official 2024 undergraduate admission daily reports."""

from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import httpx
import pymupdf

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    fetch_verified_document,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "yunnan.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "yunnan"
USER_AGENT = "HaidongqingAdmissionsData/0.37 (+official-source-verification)"
CATEGORY_PATTERN = re.compile(r"地方专项批|国家专项批|一本预科|一本")
TRACK_PATTERN = re.compile(r"文史|理工")
UNIVERSITY_CODE_PATTERN = re.compile(r"[0-9][0-9A-Z]{3}")
UNIVERSITY_NAME_PATTERN = re.compile(r"[\u4e00-\u9fff].*")
INTEGER_PATTERN = re.compile(r"\d+")
TRACK_CODES = {"文史": "WS", "理工": "LG"}
CATEGORY_CODES = {"一本": "YB", "一本预科": "YK", "国家专项批": "GJ", "地方专项批": "DF"}
BASE_HEADERS = ["批次名称", "科类名称", "院校代号", "院校名称", "人数", "最高分"]


def extract_token(value: object, pattern: re.Pattern[str], field: str, source_row: int) -> str:
    match = pattern.search(str(value or ""))
    if match is None:
        raise RuntimeError(f"云南录取日报第 {source_row} 条{field}异常：{value!r}")
    return match.group(0)


def optional_score(value: object, field: str, source_row: int) -> int | None:
    text = str(value or "")
    match = INTEGER_PATTERN.search(text)
    if match is None:
        if re.search(r"[\u4e00-\u9fff0-9]", text):
            raise RuntimeError(f"云南录取日报第 {source_row} 条{field}异常：{value!r}")
        return None
    score = int(match.group(0))
    if not 0 <= score <= 750:
        raise RuntimeError(f"云南录取日报第 {source_row} 条{field}越界：{score}")
    return score


def parse_data_row(values: list[object], source_row: int, score_stages: list[str]) -> dict[str, object]:
    if len(values) != 6 + len(score_stages):
        raise RuntimeError(f"云南录取日报第 {source_row} 条列数变化：{len(values)}")
    category = extract_token(values[0], CATEGORY_PATTERN, "批次", source_row)
    track = extract_token(values[1], TRACK_PATTERN, "科类", source_row)
    university_code = extract_token(values[2], UNIVERSITY_CODE_PATTERN, "院校代号", source_row)
    university_name = extract_token(values[3], UNIVERSITY_NAME_PATTERN, "院校名称", source_row)
    admitted_count = int(extract_token(values[4], INTEGER_PATTERN, "人数", source_row))
    highest_score = int(extract_token(values[5], INTEGER_PATTERN, "最高分", source_row))
    if admitted_count <= 0:
        raise RuntimeError(f"云南录取日报第 {source_row} 条人数异常：{admitted_count}")
    if not 0 <= highest_score <= 750:
        raise RuntimeError(f"云南录取日报第 {source_row} 条最高分越界：{highest_score}")

    stage_scores = [
        optional_score(value, stage, source_row)
        for value, stage in zip(values[6:], score_stages, strict=True)
    ]
    published_scores = [score for score in stage_scores if score is not None]
    if not published_scores:
        raise RuntimeError(f"云南录取日报第 {source_row} 条未发布任何志愿阶段最低分")
    if any(score > highest_score for score in published_scores):
        raise RuntimeError(f"云南录取日报第 {source_row} 条最低分高于最高分")
    min_score = min(published_scores)
    score_notes = [f"最高录取分：{highest_score}"]
    score_notes.extend(
        f"{stage}：{score}"
        for stage, score in zip(score_stages, stage_scores, strict=True)
        if score is not None
    )
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": f"{TRACK_CODES[track]}-{CATEGORY_CODES[category]}",
        "major_name": f"{track}类·{category}·录取日报",
        "plan_count": None,
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_score_text": str(min_score),
        "min_rank": None,
        "min_rank_text": None,
        "tie_breaker": "；".join(score_notes),
        "category": category,
        "track": track,
        "stage_scores": stage_scores,
    }


def normalized_header(value: object) -> str:
    return "".join(re.findall(r"[\u4e00-\u9fff]+", str(value or "")))


def parse_pdf(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    category_counts: Counter[str] = Counter()
    track_counts: Counter[str] = Counter()
    score_nonempty = [0] * len(document["score_stages"])
    expected_page_rows = [int(value) for value in document["expected_page_rows"]]
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        if len(pdf) != int(document["expected_page_count"]):
            raise RuntimeError(f"{document['filename']} 页数变化：{len(pdf)}")
        if len(expected_page_rows) != len(pdf):
            raise RuntimeError(f"{document['filename']} 页行数清单与页数不一致")
        first_text = pdf[0].get_text()
        if str(document["title"]) not in first_text:
            raise RuntimeError(f"{document['filename']} 首页标题变化")

        expected_headers = BASE_HEADERS + [str(value) for value in document["score_stages"]]
        if len(expected_headers) != int(document["expected_column_count"]):
            raise RuntimeError(f"{document['filename']} 清单列数与志愿阶段数量不一致")
        for page_number, page in enumerate(pdf, start=1):
            tables = page.find_tables().tables
            if len(tables) != 1:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表格数量变化：{len(tables)}")
            table = tables[0].extract()
            headers = [normalized_header(value) for value in table[0]]
            if headers != expected_headers:
                raise RuntimeError(f"{document['filename']} 第 {page_number} 页表头变化：{headers}")
            page_rows = table[1:]
            if len(page_rows) != expected_page_rows[page_number - 1]:
                raise RuntimeError(
                    f"{document['filename']} 第 {page_number} 页有效行数变化："
                    f"预期 {expected_page_rows[page_number - 1]}，实际 {len(page_rows)}"
                )
            for values in page_rows:
                row = parse_data_row(values, len(rows) + 2, list(document["score_stages"]))
                category_counts[str(row.pop("category"))] += 1
                track_counts[str(row.pop("track"))] += 1
                for index, score in enumerate(row.pop("stage_scores")):
                    score_nonempty[index] += score is not None
                rows.append(row)

    expected_categories = {key: int(value) for key, value in document["expected_category_rows"].items()}
    expected_tracks = {key: int(value) for key, value in document["expected_track_rows"].items()}
    if dict(category_counts) != expected_categories:
        raise RuntimeError(f"{document['filename']} 批次行数变化：{dict(category_counts)}")
    if dict(track_counts) != expected_tracks:
        raise RuntimeError(f"{document['filename']} 科类行数变化：{dict(track_counts)}")
    if score_nonempty != [int(value) for value in document["expected_score_nonempty"]]:
        raise RuntimeError(f"{document['filename']} 各志愿阶段有效分数数量变化：{score_nonempty}")
    keys = [(row["university_code"], row["major_code"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{document['filename']} 科类、批次与院校组合出现重复")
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
            payload, digest, size = fetch_verified_document(
                client, document, args.download_dir, not args.no_download,
            )
            rows = parse_pdf(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    keys: dict[tuple[int, str, str], str] = {}
    for document, _, _, rows in staged:
        for row in rows:
            key = (int(document["admission_year"]), str(row["university_code"]), str(row["major_code"]))
            if key in keys:
                raise RuntimeError(
                    f"云南录取日报跨文件重复院校、批次和科类：{key}，来源 {keys[key]} / {document['id']}"
                )
            keys[key] = str(document["id"])
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Yunnan rows into {args.database}")


if __name__ == "__main__":
    main()
