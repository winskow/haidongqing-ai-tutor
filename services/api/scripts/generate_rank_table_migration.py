"""Generate the checked-in Supabase rank-table seed migration from verified snapshots."""

from __future__ import annotations

import json
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = API_ROOT.parents[1]
DATA_SOURCES = API_ROOT / "data_sources"
OUTPUT = REPOSITORY_ROOT / "supabase" / "migrations" / "202609080001_v043_rank_tables.sql"


def quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def main() -> None:
    manifests = [
        json.loads((DATA_SOURCES / name).read_text(encoding="utf-8"))
        for name in ("zhejiang_rank_table.json", "shandong_rank_table.json")
    ]
    lines = [
        "-- V0.43 浙江、山东2026官方一分一段表。",
        "create table public.admission_rank_table_sources (",
        "  id text primary key, province_code text not null, admission_year integer not null check (admission_year >= 2020),",
        "  track text not null, candidate_category text not null, title text not null, page_url text not null unique,",
        "  download_url text not null, file_sha256 text not null check (length(file_sha256) = 64),",
        "  file_size integer not null check (file_size > 0), row_count integer not null check (row_count > 0),",
        "  retrieved_at timestamptz not null, data_status text not null check (data_status in ('official','expired'))",
        ");",
        "create table public.admission_rank_table_entries (",
        "  id text primary key, source_id text not null references public.admission_rank_table_sources(id) on delete cascade,",
        "  province_code text not null, admission_year integer not null, track text not null, candidate_category text not null,",
        "  source_row integer not null, score integer not null check (score between 0 and 1500), score_text text not null,",
        "  count_at_score integer not null check (count_at_score >= 0), cumulative_count integer not null check (cumulative_count >= 0),",
        "  data_status text not null check (data_status in ('official','expired')), unique(source_id,source_row)",
        ");",
        "create index admission_rank_table_lookup_idx on public.admission_rank_table_entries (province_code,admission_year desc,candidate_category,score desc);",
        "alter table public.admission_rank_table_sources enable row level security;",
        "alter table public.admission_rank_table_entries enable row level security;",
        "create policy \"authenticated users can read rank table sources\" on public.admission_rank_table_sources for select to authenticated using (true);",
        "create policy \"authenticated users can read rank table entries\" on public.admission_rank_table_entries for select to authenticated using (true);",
        "insert into public.admission_rank_table_sources (id,province_code,admission_year,track,candidate_category,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) values",
    ]
    sources: list[str] = []
    entries: list[str] = []
    for manifest in manifests:
        for document in manifest["documents"]:
            sources.append("  (" + ",".join((
                quote(document["id"]), quote(manifest["province_code"]), str(document["admission_year"]),
                quote(document["track"]), quote(document["candidate_category"]), quote(document["title"]),
                quote(document["page_url"]), quote(document["download_url"]), quote(document["expected_sha256"]),
                str(document["file_size"]), str(document["expected_row_count"]), quote(document["retrieved_at"]),
                quote("official"),
            )) + ")")
            normalized = json.loads((DATA_SOURCES / document["normalized_file"]).read_text(encoding="utf-8"))
            for row in normalized:
                entries.append("  (" + ",".join((
                    quote(f"{document['id']}-{row['source_row']}"), quote(document["id"]),
                    quote(manifest["province_code"]), str(document["admission_year"]), quote(document["track"]),
                    quote(document["candidate_category"]), str(row["source_row"]), str(row["score"]),
                    quote(row["score_text"]), str(row["count_at_score"]), str(row["cumulative_count"]), quote("official"),
                )) + ")")
    lines.append(",\n".join(sources) + ";")
    lines.append("insert into public.admission_rank_table_entries (id,source_id,province_code,admission_year,track,candidate_category,source_row,score,score_text,count_at_score,cumulative_count,data_status) values")
    lines.append(",\n".join(entries) + ";")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated {OUTPUT} with {len(entries)} entries")


if __name__ == "__main__":
    main()
