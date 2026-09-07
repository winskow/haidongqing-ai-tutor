"""Verify and atomically import official regional ordinary-class score lines."""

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

MANIFEST_PATHS = (
    API_ROOT / "data_sources" / "henan_score_lines.json",
    API_ROOT / "data_sources" / "jilin_score_lines.json",
    API_ROOT / "data_sources" / "sichuan_score_lines.json",
    API_ROOT / "data_sources" / "xizang_score_lines.json",
)
DEFAULT_DATABASE = API_ROOT / "data" / "haidongqing.db"
DEFAULT_DOWNLOAD_DIR = API_ROOT / "data" / "imports" / "score_lines"
USER_AGENT = "HaidongqingAdmissionsData/0.41 (+official-source-verification)"


class VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", value)


def verify_and_parse(payload: bytes, document: dict[str, object]) -> list[dict[str, object]]:
    digest = hashlib.sha256(payload).hexdigest()
    if digest != document["expected_sha256"]:
        raise RuntimeError(f"{document['title']} 页面 SHA-256 变化，停止导入：{digest}")
    if len(payload) != int(document["page_size"]):
        raise RuntimeError(f"{document['title']} 页面大小变化，停止导入：{len(payload)}")

    parser = VisibleTextParser()
    parser.feed(payload.decode("utf-8", errors="strict"))
    visible_text = normalize_text(" ".join(parser.parts))
    if normalize_text(str(document["title"])) not in visible_text:
        raise RuntimeError(f"{document['title']} 页面标题变化")

    lines = [dict(line) for line in document["lines"]]
    line_types = [str(line["line_type"]) for line in lines]
    if len(line_types) != len(set(line_types)):
        raise RuntimeError(f"{document['title']} 清单包含重复 line_type")
    for line in lines:
        score = float(line["score"])
        if not 0 <= score <= 750:
            raise RuntimeError(f"{document['title']} 分数越界：{score}")
        evidence = normalize_text(str(line.pop("evidence")))
        if evidence not in visible_text:
            raise RuntimeError(f"{document['title']} 未找到控制线证据：{evidence}")
        evidence_numbers = {float(value) for value in re.findall(r"\d+(?:\.\d+)?", evidence)}
        if score not in evidence_numbers:
            raise RuntimeError(f"{document['title']} 分数 {score:g} 与证据不一致")
        note = line.get("note")
        if note and normalize_text(str(note)) not in visible_text:
            raise RuntimeError(f"{document['title']} 未找到类别说明证据：{note}")
    return lines


def replace_documents(
    db: sqlite3.Connection,
    staged: list[tuple[dict[str, object], dict[str, object], bytes, list[dict[str, object]]]],
) -> None:
    with db:
        for manifest, document, payload, lines in staged:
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
    parser.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()
    args.download_dir.mkdir(parents=True, exist_ok=True)

    staged: list[tuple[dict[str, object], dict[str, object], bytes, list[dict[str, object]]]] = []
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for manifest_path in MANIFEST_PATHS:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for document in manifest["documents"]:
                cache_path = args.download_dir / f"{document['id']}.html"
                if args.no_download:
                    payload = cache_path.read_bytes()
                else:
                    response = client.get(document["page_url"])
                    response.raise_for_status()
                    payload = response.content
                    cache_path.write_bytes(payload)
                lines = verify_and_parse(payload, document)
                staged.append((manifest, document, payload, lines))
                print(f"{document['id']}: {len(lines)} lines, sha256={hashlib.sha256(payload).hexdigest()[:12]}...")

    document_ids = [str(item[1]["id"]) for item in staged]
    if len(document_ids) != len(set(document_ids)):
        raise RuntimeError("地区批次线清单包含重复来源 ID")
    SQLiteRepository(args.database)
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys = ON")
        replace_documents(db, staged)
    print(f"Imported {sum(len(item[3]) for item in staged)} official regional score lines into {args.database}")


if __name__ == "__main__":
    main()
