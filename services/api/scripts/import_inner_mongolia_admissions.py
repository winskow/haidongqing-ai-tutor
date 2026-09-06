"""Download, verify and import Inner Mongolia official undergraduate filing JSON."""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
from pathlib import Path

import httpx

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.repositories import SQLiteRepository  # noqa: E402
from scripts.import_official_history_common import (  # noqa: E402
    clean_cell,
    fetch_verified_document,
    replace_documents,
    validate_row_count,
)

MANIFEST_PATH = API_ROOT / "data_sources" / "inner_mongolia.json"
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "inner_mongolia"
USER_AGENT = "HaidongqingAdmissionsData/0.32 (+official-source-verification)"
CODE = re.compile(r"^[0-9A-Z]{3}$")
TRACKS = {"历史类", "历史类(专项类)", "物理类", "物理类(专项类)"}
PLAN_TYPES = {"普通类", "民族班"}


def number(value: object, field: str, *, integer: bool = False) -> int | float:
    text = clean_cell(value)
    try:
        parsed = float(text)
    except ValueError as error:
        raise RuntimeError(f"内蒙古投档表{field}不是数字：{text!r}") from error
    if not math.isfinite(parsed):
        raise RuntimeError(f"内蒙古投档表{field}不是有限数字：{text!r}")
    if integer:
        if not parsed.is_integer():
            raise RuntimeError(f"内蒙古投档表{field}应为整数：{text!r}")
        return int(parsed)
    return int(parsed) if parsed.is_integer() else parsed


def parse_data_row(value: dict[str, object], source_row: int, expected_fields: list[str]) -> dict[str, object]:
    if sorted(value) != expected_fields:
        raise RuntimeError(f"内蒙古投档表字段变化：{sorted(value)}")
    batch = clean_cell(value["PCMC"])
    track = clean_cell(value["KLMC"])
    plan_type = clean_cell(value["JHLBMC"])
    university_code = clean_cell(value["YXDH"])
    university_name = clean_cell(value["YXMC"])
    group_code = clean_cell(value["ZYZDH"])
    if batch != "本科批" or track not in TRACKS or plan_type not in PLAN_TYPES:
        raise RuntimeError(f"内蒙古投档表批次、科类或计划类别异常：{value}")
    if not CODE.fullmatch(university_code) or not university_name or not CODE.fullmatch(group_code):
        raise RuntimeError(f"内蒙古投档表院校或专业组字段异常：{value}")
    highest_score = number(value["ZGF"], "最高分")
    min_score = number(value["ZDF"], "最低分")
    admitted_count = number(value["TDRS"], "人数", integer=True)
    if not 0 <= float(min_score) <= float(highest_score) <= 750 or admitted_count <= 0:
        raise RuntimeError(f"内蒙古投档表分数或人数越界：{value}")
    tie_fields = [
        ("语数之和", "ZDF_YSZH", 300), ("语数最高", "ZDF_YSZG", 150),
        ("外语", "ZDF_WY", 150), ("首选科目", "SXKM", 100),
        ("再选科目1", "CXKM1", 100), ("再选科目2", "CXKM2", 100),
        ("志愿序号", "ZYSX", 60),
    ]
    tie_values = []
    for label, key, maximum in tie_fields:
        parsed = number(value[key], label)
        if not 0 <= float(parsed) <= maximum:
            raise RuntimeError(f"内蒙古投档表{label}越界：{value}")
        tie_values.append(f"{label}{parsed}")
    return {
        "source_row": source_row,
        "university_code": university_code,
        "university_name": university_name,
        "major_code": group_code,
        "major_name": f"{track}·专业组{group_code}（{plan_type}）",
        "admitted_count": admitted_count,
        "min_score": min_score,
        "min_rank": None,
        "tie_breaker": f"最高分{highest_score}；" + "；".join(tie_values),
    }


def parse_json(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    try:
        raw_rows = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{document['filename']} 不是有效 UTF-8 JSON") from error
    if not isinstance(raw_rows, list):
        raise RuntimeError(f"{document['filename']} 顶层结构不是数组")
    expected_fields = sorted(str(field) for field in document["expected_fields"])
    rows = [parse_data_row(value, index, expected_fields) for index, value in enumerate(raw_rows, start=2)]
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
            rows = parse_json(payload, document)
            staged.append((document, digest, size, rows))
            print(f"{document['id']}: {len(rows)} rows, sha256={digest[:12]}...")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, manifest, staged)
        db.commit()
    print(f"Imported {sum(len(item[3]) for item in staged)} official Inner Mongolia rows into {args.database}")


if __name__ == "__main__":
    main()
