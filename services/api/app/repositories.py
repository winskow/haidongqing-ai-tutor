import json
import hashlib
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from .schemas import (
    AccountIdentity, AdmissionArticle, AdmissionDataSource, AdmissionHistoricalResult, AdmissionProgram,
    AdmissionRankTableEntry, AdmissionRankTableSource, AdmissionScoreLine, AdmissionScoreLineSource, ContentReport, ContentReportInput, ContentReportReviewInput, ContentReportStatus, ConversationSummary, ExamInput, ExamRecord, GoalInput,
    LearningDashboard, LearningGoal, LegalConsentInput, LegalConsentStatus, MembershipEntitlement, MemoryCandidate,
    Message, OperationsContentReport, Profile, ProfileInput, StudentMemory, StudyTask, SubjectScore,
    SubjectTarget, TaskUpdate, WeeklyReview,
)
from .admissions_seed import ADMISSION_ARTICLES, DEMO_ADMISSION_PROGRAMS

SQLITE_INITIALIZE_LOCK = Lock()


class RepositorySchemaError(RuntimeError):
    """Raised when the data store is reachable but required migrations are missing."""


def now() -> datetime:
    return datetime.now(timezone.utc)


def memory_fingerprint(data: MemoryCandidate) -> str:
    normalized = "|".join((
        data.memory_type,
        (data.subject or "").strip().lower(),
        "".join(data.content.lower().split()),
    ))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class Repository(ABC):
    @abstractmethod
    async def check_connection(self) -> None: ...
    @abstractmethod
    async def resolve_identity(self, provider: str, provider_subject: str, email: str = "", free_daily_limit: int = 20) -> str: ...
    @abstractmethod
    async def find_identity(self, provider: str, provider_subject: str) -> str | None: ...
    @abstractmethod
    async def list_identities(self, user_id: str) -> list[AccountIdentity]: ...
    @abstractmethod
    async def get_entitlement(self, user_id: str, free_daily_limit: int = 20) -> MembershipEntitlement: ...
    @abstractmethod
    async def delete_account(self, user_id: str, current_provider: str, current_subject: str) -> None: ...
    @abstractmethod
    async def get_legal_consent(self, user_id: str, current_policy_version: str) -> LegalConsentStatus: ...
    @abstractmethod
    async def save_legal_consent(self, user_id: str, data: LegalConsentInput, current_policy_version: str) -> LegalConsentStatus: ...
    @abstractmethod
    async def record_ai_usage(self, user_id: str, input_chars: int, output_chars: int, input_tokens: int = 0, output_tokens: int = 0) -> MembershipEntitlement: ...
    @abstractmethod
    async def create_account_link_code(self, target_user_id: str, code_hash: str, expires_at: datetime) -> None: ...
    @abstractmethod
    async def claim_account_link_code(self, source_user_id: str, code_hash: str) -> str: ...
    @abstractmethod
    async def list_admission_programs(self, province_code: str, admission_year: int, keyword: str = "", limit: int = 100) -> list[AdmissionProgram]: ...
    @abstractmethod
    async def list_admission_articles(self, province_code: str | None = None, category: str = "", limit: int = 30) -> list[AdmissionArticle]: ...
    @abstractmethod
    async def list_admission_history(self, province_code: str, keyword: str = "", admission_year: int | None = None, batch: str = "", target_rank: int | None = None, limit: int = 30) -> tuple[list[AdmissionHistoricalResult], int]: ...
    @abstractmethod
    async def list_admission_sources(self, province_code: str) -> list[AdmissionDataSource]: ...
    @abstractmethod
    async def list_admission_score_lines(self, province_code: str, admission_year: int | None = None) -> tuple[list[AdmissionScoreLineSource], list[AdmissionScoreLine]]: ...
    @abstractmethod
    async def list_admission_rank_table(self, province_code: str, admission_year: int | None = None, candidate_category: str = "", score: int | None = None, limit: int = 1000) -> tuple[list[AdmissionRankTableSource], list[AdmissionRankTableEntry]]: ...
    @abstractmethod
    async def upsert_profile(self, user_id: str, data: ProfileInput) -> Profile: ...
    @abstractmethod
    async def get_profile(self, user_id: str) -> Profile | None: ...
    @abstractmethod
    async def get_or_create_conversation(self, user_id: str) -> tuple[str, str]: ...
    @abstractmethod
    async def list_messages(self, user_id: str, conversation_id: str) -> list[Message]: ...
    @abstractmethod
    async def list_recent_messages(self, user_id: str, conversation_id: str, limit: int = 8) -> list[Message]: ...
    @abstractmethod
    async def add_message(self, user_id: str, conversation_id: str, role: str, content: str) -> Message: ...
    @abstractmethod
    async def create_content_report(self, user_id: str, data: ContentReportInput) -> ContentReport: ...
    @abstractmethod
    async def list_content_reports(self, user_id: str, limit: int = 1_000) -> list[ContentReport]: ...
    @abstractmethod
    async def list_content_reports_for_operations(self, report_status: ContentReportStatus | None = None, limit: int = 100) -> list[OperationsContentReport]: ...
    @abstractmethod
    async def review_content_report(self, report_id: str, data: ContentReportReviewInput) -> OperationsContentReport: ...
    @abstractmethod
    async def create_exam(self, user_id: str, data: ExamInput) -> ExamRecord: ...
    @abstractmethod
    async def list_exams(self, user_id: str, limit: int = 10) -> list[ExamRecord]: ...
    @abstractmethod
    async def upsert_goal(self, user_id: str, data: GoalInput) -> LearningGoal: ...
    @abstractmethod
    async def get_goal(self, user_id: str) -> LearningGoal | None: ...
    @abstractmethod
    async def replace_plan(self, user_id: str, start, end, tasks: list[dict]) -> list[StudyTask]: ...
    @abstractmethod
    async def list_tasks(self, user_id: str, start, end) -> list[StudyTask]: ...
    @abstractmethod
    async def update_task(self, user_id: str, task_id: str, data: TaskUpdate) -> StudyTask: ...
    @abstractmethod
    async def save_review(self, user_id: str, week_start, dashboard: LearningDashboard, summary: str) -> WeeklyReview: ...
    @abstractmethod
    async def list_reviews(self, user_id: str, limit: int = 12) -> list[WeeklyReview]: ...
    @abstractmethod
    async def get_memory_enabled(self, user_id: str) -> bool: ...
    @abstractmethod
    async def set_memory_enabled(self, user_id: str, enabled: bool) -> bool: ...
    @abstractmethod
    async def list_memories(self, user_id: str, limit: int = 50) -> list[StudentMemory]: ...
    @abstractmethod
    async def upsert_memory(self, user_id: str, data: MemoryCandidate, conversation_id: str | None, source_message_id: str | None) -> StudentMemory: ...
    @abstractmethod
    async def delete_memory(self, user_id: str, memory_id: str) -> bool: ...
    @abstractmethod
    async def clear_memories(self, user_id: str) -> None: ...
    @abstractmethod
    async def get_conversation_summary(self, user_id: str, conversation_id: str) -> ConversationSummary | None: ...
    @abstractmethod
    async def save_conversation_summary(self, user_id: str, conversation_id: str, summary: str, processed_message_count: int) -> ConversationSummary: ...


class SQLiteRepository(Repository):
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        # FastAPI may resolve the cached dependency concurrently on first load.
        # Serialize schema upgrades so two workers cannot add the same legacy column.
        with SQLITE_INITIALIZE_LOCK:
            self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _session(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    async def check_connection(self) -> None:
        with self._session() as db:
            db.execute("SELECT 1").fetchone()
            columns = {row[1] for row in db.execute("PRAGMA table_info(ai_usage_daily)").fetchall()}
            if not {"input_tokens", "output_tokens"} <= columns:
                raise RepositorySchemaError("ai_usage_daily token columns are missing")

    def _initialize(self):
        with self._session() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS content_reports (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, message_id TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE, reason TEXT NOT NULL CHECK(reason IN ('inaccurate','harmful','privacy','other')), detail TEXT, status TEXT NOT NULL DEFAULT 'pending', resolution_message TEXT, reviewed_at TEXT, resolved_at TEXT, created_at TEXT NOT NULL, UNIQUE(user_id,message_id));
                CREATE TABLE IF NOT EXISTS exams (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, exam_name TEXT NOT NULL, exam_date TEXT NOT NULL, total_score REAL NOT NULL, rank INTEGER, total_students INTEGER, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS subject_scores (id TEXT PRIMARY KEY, exam_id TEXT NOT NULL REFERENCES exams(id) ON DELETE CASCADE, subject TEXT NOT NULL, score REAL NOT NULL, full_score REAL NOT NULL, UNIQUE(exam_id, subject));
                CREATE TABLE IF NOT EXISTS goals (id TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT NULL, title TEXT NOT NULL, target_university TEXT, target_major TEXT, target_total_score REAL, target_rank INTEGER, target_date TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS subject_targets (id TEXT PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goals(id) ON DELETE CASCADE, subject TEXT NOT NULL, target_score REAL NOT NULL, full_score REAL NOT NULL, UNIQUE(goal_id, subject));
                CREATE TABLE IF NOT EXISTS study_tasks (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, subject TEXT, knowledge_point TEXT, content TEXT, scheduled_date TEXT NOT NULL, estimated_minutes INTEGER NOT NULL, actual_minutes INTEGER, status TEXT NOT NULL, result_note TEXT, source_reason TEXT, completed_at TEXT, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS weekly_reviews (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, week_start TEXT NOT NULL, task_completion_rate REAL NOT NULL, study_minutes INTEGER NOT NULL, score_closeness REAL NOT NULL, continuity REAL NOT NULL, goal_achievement_index REAL NOT NULL, summary TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(user_id, week_start));
                CREATE TABLE IF NOT EXISTS memory_settings (user_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS student_memories (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, memory_type TEXT NOT NULL, subject TEXT, content TEXT NOT NULL, importance INTEGER NOT NULL, confidence REAL NOT NULL, source_conversation_id TEXT REFERENCES conversations(id) ON DELETE SET NULL, source_message_id TEXT REFERENCES messages(id) ON DELETE SET NULL, fingerprint TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1, expires_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(user_id, fingerprint));
                CREATE TABLE IF NOT EXISTS conversation_summaries (conversation_id TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE, user_id TEXT NOT NULL, summary TEXT NOT NULL, processed_message_count INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS app_users (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS account_identities (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, provider TEXT NOT NULL, provider_subject TEXT NOT NULL, email TEXT, created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL, UNIQUE(provider, provider_subject));
                CREATE TABLE IF NOT EXISTS entitlements (user_id TEXT PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE, tier TEXT NOT NULL DEFAULT 'free', status TEXT NOT NULL DEFAULT 'active', ai_daily_message_limit INTEGER NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ai_usage_daily (user_id TEXT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, usage_date TEXT NOT NULL, message_count INTEGER NOT NULL DEFAULT 0, input_chars INTEGER NOT NULL DEFAULT 0, output_chars INTEGER NOT NULL DEFAULT 0, input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL, PRIMARY KEY(user_id, usage_date));
                CREATE TABLE IF NOT EXISTS account_link_codes (id TEXT PRIMARY KEY, target_user_id TEXT NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, code_hash TEXT UNIQUE NOT NULL, expires_at TEXT NOT NULL, used_at TEXT, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS legal_consents (user_id TEXT PRIMARY KEY REFERENCES app_users(id) ON DELETE CASCADE, policy_version TEXT NOT NULL, age_group TEXT NOT NULL, guardian_confirmed INTEGER NOT NULL DEFAULT 0, ai_data_consent INTEGER NOT NULL DEFAULT 0, ai_data_consent_at TEXT, accepted_documents TEXT NOT NULL, accepted_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS admission_programs (id TEXT PRIMARY KEY, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, batch TEXT NOT NULL, university_code TEXT NOT NULL, university_name TEXT NOT NULL, major_code TEXT NOT NULL, major_name TEXT NOT NULL, choice_group_code TEXT, city TEXT, university_type TEXT, education_level TEXT NOT NULL, required_subjects TEXT NOT NULL, requirement_mode TEXT NOT NULL, plan_count INTEGER, tuition INTEGER, min_score REAL, min_rank INTEGER, source_label TEXT NOT NULL, source_url TEXT, data_status TEXT NOT NULL, UNIQUE(province_code,admission_year,university_code,major_code));
                CREATE TABLE IF NOT EXISTS admission_articles (id TEXT PRIMARY KEY, province_code TEXT, category TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL, published_at TEXT, source_name TEXT NOT NULL, source_url TEXT UNIQUE NOT NULL, is_official INTEGER NOT NULL, is_pinned INTEGER NOT NULL, data_status TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS admission_source_documents (id TEXT PRIMARY KEY, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, batch TEXT NOT NULL, title TEXT NOT NULL, page_url TEXT NOT NULL UNIQUE, download_url TEXT NOT NULL, file_sha256 TEXT NOT NULL, file_size INTEGER NOT NULL, row_count INTEGER NOT NULL, retrieved_at TEXT NOT NULL, data_status TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS admission_historical_results (id TEXT PRIMARY KEY, source_document_id TEXT NOT NULL REFERENCES admission_source_documents(id) ON DELETE CASCADE, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, batch TEXT NOT NULL, source_row INTEGER NOT NULL, university_code TEXT NOT NULL, university_name TEXT NOT NULL, major_code TEXT NOT NULL, major_name TEXT NOT NULL, plan_count INTEGER, admitted_count INTEGER, min_score REAL, min_score_text TEXT, min_rank INTEGER, min_rank_text TEXT, tie_breaker TEXT, data_status TEXT NOT NULL, UNIQUE(source_document_id, source_row));
                CREATE TABLE IF NOT EXISTS admission_score_line_sources (id TEXT PRIMARY KEY, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, title TEXT NOT NULL, page_url TEXT NOT NULL UNIQUE, page_sha256 TEXT NOT NULL CHECK(length(page_sha256)=64), page_size INTEGER NOT NULL CHECK(page_size>0), line_count INTEGER NOT NULL CHECK(line_count>=0), retrieved_at TEXT NOT NULL, data_status TEXT NOT NULL CHECK(data_status IN ('official','expired')));
                CREATE TABLE IF NOT EXISTS admission_score_lines (id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES admission_score_line_sources(id) ON DELETE CASCADE, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, category TEXT NOT NULL, line_type TEXT NOT NULL, line_name TEXT NOT NULL, score REAL NOT NULL CHECK(score>=0 AND score<=1500), note TEXT, data_status TEXT NOT NULL CHECK(data_status IN ('official','expired')), UNIQUE(source_id,line_type));
                CREATE TABLE IF NOT EXISTS admission_rank_table_sources (id TEXT PRIMARY KEY, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, track TEXT NOT NULL, candidate_category TEXT NOT NULL, title TEXT NOT NULL, page_url TEXT NOT NULL UNIQUE, download_url TEXT NOT NULL, file_sha256 TEXT NOT NULL CHECK(length(file_sha256)=64), file_size INTEGER NOT NULL CHECK(file_size>0), row_count INTEGER NOT NULL CHECK(row_count>0), retrieved_at TEXT NOT NULL, data_status TEXT NOT NULL CHECK(data_status IN ('official','expired')));
                CREATE TABLE IF NOT EXISTS admission_rank_table_entries (id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES admission_rank_table_sources(id) ON DELETE CASCADE, province_code TEXT NOT NULL, admission_year INTEGER NOT NULL, track TEXT NOT NULL, candidate_category TEXT NOT NULL, source_row INTEGER NOT NULL, score INTEGER NOT NULL CHECK(score>=0 AND score<=1500), score_text TEXT NOT NULL, count_at_score INTEGER NOT NULL CHECK(count_at_score>=0), cumulative_count INTEGER NOT NULL CHECK(cumulative_count>=0), data_status TEXT NOT NULL CHECK(data_status IN ('official','expired')), UNIQUE(source_id,source_row));
                CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_exams_user_date ON exams(user_id, exam_date DESC);
                CREATE INDEX IF NOT EXISTS idx_tasks_user_date ON study_tasks(user_id, scheduled_date);
                CREATE INDEX IF NOT EXISTS idx_memories_user_active ON student_memories(user_id, is_active, importance DESC, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_account_identities_user ON account_identities(user_id);
                CREATE INDEX IF NOT EXISTS idx_account_link_codes_expiry ON account_link_codes(expires_at, used_at);
                CREATE INDEX IF NOT EXISTS idx_admission_programs_lookup ON admission_programs(province_code, admission_year, min_rank);
                CREATE INDEX IF NOT EXISTS idx_admission_articles_feed ON admission_articles(category, province_code, is_pinned DESC, published_at DESC);
                CREATE INDEX IF NOT EXISTS idx_admission_history_lookup ON admission_historical_results(province_code, admission_year DESC, university_name, major_name, min_rank);
                CREATE INDEX IF NOT EXISTS idx_admission_history_source ON admission_historical_results(source_document_id, source_row);
                CREATE INDEX IF NOT EXISTS idx_admission_score_lines_lookup ON admission_score_lines(province_code, admission_year DESC, line_type);
                CREATE INDEX IF NOT EXISTS idx_admission_rank_table_lookup ON admission_rank_table_entries(province_code, admission_year DESC, candidate_category, score DESC);
            """)
            program_columns = {row[1] for row in db.execute("PRAGMA table_info(admission_programs)").fetchall()}
            if "choice_group_code" not in program_columns:
                db.execute("ALTER TABLE admission_programs ADD COLUMN choice_group_code TEXT")
            history_columns = {row[1] for row in db.execute("PRAGMA table_info(admission_historical_results)").fetchall()}
            if "admitted_count" not in history_columns:
                db.execute("ALTER TABLE admission_historical_results ADD COLUMN admitted_count INTEGER")
            if "tie_breaker" not in history_columns:
                db.execute("ALTER TABLE admission_historical_results ADD COLUMN tie_breaker TEXT")
            if "min_score_text" not in history_columns:
                db.execute("ALTER TABLE admission_historical_results ADD COLUMN min_score_text TEXT")
            if "min_rank_text" not in history_columns:
                db.execute("ALTER TABLE admission_historical_results ADD COLUMN min_rank_text TEXT")
            task_columns = {row[1] for row in db.execute("PRAGMA table_info(study_tasks)").fetchall()}
            if "knowledge_point" not in task_columns:
                db.execute("ALTER TABLE study_tasks ADD COLUMN knowledge_point TEXT")
            consent_columns = {row[1] for row in db.execute("PRAGMA table_info(legal_consents)").fetchall()}
            if "ai_data_consent" not in consent_columns:
                db.execute("ALTER TABLE legal_consents ADD COLUMN ai_data_consent INTEGER NOT NULL DEFAULT 0")
            if "ai_data_consent_at" not in consent_columns:
                db.execute("ALTER TABLE legal_consents ADD COLUMN ai_data_consent_at TEXT")
            report_columns = {row[1] for row in db.execute("PRAGMA table_info(content_reports)").fetchall()}
            if "resolution_message" not in report_columns:
                db.execute("ALTER TABLE content_reports ADD COLUMN resolution_message TEXT")
            if "reviewed_at" not in report_columns:
                db.execute("ALTER TABLE content_reports ADD COLUMN reviewed_at TEXT")
            if "resolved_at" not in report_columns:
                db.execute("ALTER TABLE content_reports ADD COLUMN resolved_at TEXT")
            usage_columns = {row[1] for row in db.execute("PRAGMA table_info(ai_usage_daily)").fetchall()}
            if "input_tokens" not in usage_columns:
                db.execute("ALTER TABLE ai_usage_daily ADD COLUMN input_tokens INTEGER NOT NULL DEFAULT 0")
            if "output_tokens" not in usage_columns:
                db.execute("ALTER TABLE ai_usage_daily ADD COLUMN output_tokens INTEGER NOT NULL DEFAULT 0")
            score_line_manifests = sorted(
                (Path(__file__).resolve().parents[1] / "data_sources").glob("*_score_lines.json")
            )
            for manifest_path in score_line_manifests:
                score_lines_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                for document in score_lines_manifest["documents"]:
                    db.execute(
                        "INSERT OR REPLACE INTO admission_score_line_sources(id,province_code,admission_year,title,page_url,page_sha256,page_size,line_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (
                            document["id"], score_lines_manifest["province_code"], document["admission_year"],
                            document["title"], document["page_url"], document["expected_sha256"],
                            document["page_size"], len(document["lines"]), document["retrieved_at"], "official",
                        ),
                    )
                    for line in document["lines"]:
                        db.execute(
                            "INSERT OR REPLACE INTO admission_score_lines(id,source_id,province_code,admission_year,category,line_type,line_name,score,note,data_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (
                                f"{document['id']}-{line['line_type']}", document["id"], score_lines_manifest["province_code"],
                                document["admission_year"], line["category"], line["line_type"], line["line_name"],
                                line["score"], line.get("note"), "official",
                            ),
                        )
            rank_table_manifests = sorted(
                (Path(__file__).resolve().parents[1] / "data_sources").glob("*_rank_table.json")
            )
            for manifest_path in rank_table_manifests:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                for document in manifest["documents"]:
                    normalized_path = manifest_path.parent / document["normalized_file"]
                    rows = json.loads(normalized_path.read_text(encoding="utf-8"))
                    if len(rows) != document["expected_row_count"]:
                        raise RuntimeError(f"{document['title']} 规范化行数与清单不一致")
                    db.execute(
                        "INSERT OR REPLACE INTO admission_rank_table_sources(id,province_code,admission_year,track,candidate_category,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            document["id"], manifest["province_code"], document["admission_year"],
                            document["track"], document["candidate_category"], document["title"],
                            document["page_url"], document["download_url"], document["expected_sha256"],
                            document["file_size"], len(rows), document["retrieved_at"], "official",
                        ),
                    )
                    db.execute("DELETE FROM admission_rank_table_entries WHERE source_id=?", (document["id"],))
                    db.executemany(
                        "INSERT INTO admission_rank_table_entries(id,source_id,province_code,admission_year,track,candidate_category,source_row,score,score_text,count_at_score,cumulative_count,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(
                            f"{document['id']}-{row['source_row']}", document["id"], manifest["province_code"],
                            document["admission_year"], document["track"], document["candidate_category"],
                            row["source_row"], row["score"], row["score_text"], row["count_at_score"],
                            row["cumulative_count"], "official",
                        ) for row in rows],
                    )
            for program in DEMO_ADMISSION_PROGRAMS:
                payload = {**program, "required_subjects": json.dumps(program["required_subjects"], ensure_ascii=False)}
                columns = ",".join(payload)
                placeholders = ",".join("?" for _ in payload)
                db.execute(
                    f"INSERT OR IGNORE INTO admission_programs({columns}) VALUES({placeholders})",
                    tuple(payload.values()),
                )
            for article in ADMISSION_ARTICLES:
                db.execute(
                    "INSERT OR IGNORE INTO admission_articles(id,province_code,category,title,summary,published_at,source_name,source_url,is_official,is_pinned,data_status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        article["id"], article["province_code"], article["category"], article["title"],
                        article["summary"], article["published_at"], article["source_name"], article["source_url"],
                        article["is_official"], article["is_pinned"], article["data_status"], now().isoformat(),
                    ),
                )

    async def list_admission_programs(self, province_code: str, admission_year: int, keyword: str = "", limit: int = 100) -> list[AdmissionProgram]:
        clause = "province_code=? AND admission_year=?"
        values: list[Any] = [province_code.upper(), admission_year]
        if keyword.strip():
            clause += " AND (university_name LIKE ? OR major_name LIKE ?)"
            pattern = f"%{keyword.strip()}%"
            values.extend([pattern, pattern])
        values.append(max(1, min(limit, 500)))
        with self._session() as db:
            rows = db.execute(
                f"SELECT * FROM admission_programs WHERE {clause} ORDER BY min_rank ASC LIMIT ?",
                tuple(values),
            ).fetchall()
        return [AdmissionProgram(**{**dict(row), "required_subjects": json.loads(row["required_subjects"])}) for row in rows]

    async def list_admission_articles(self, province_code: str | None = None, category: str = "", limit: int = 30) -> list[AdmissionArticle]:
        clauses = ["data_status!='expired'"]
        values: list[Any] = []
        if province_code:
            clauses.append("(province_code=? OR province_code IS NULL)")
            values.append(province_code.upper())
        if category and category != "全部":
            clauses.append("category=?")
            values.append(category)
        values.append(max(1, min(limit, 100)))
        with self._session() as db:
            rows = db.execute(
                f"SELECT * FROM admission_articles WHERE {' AND '.join(clauses)} ORDER BY is_pinned DESC, published_at DESC LIMIT ?",
                tuple(values),
            ).fetchall()
        return [AdmissionArticle(**{**dict(row), "is_official": bool(row["is_official"]), "is_pinned": bool(row["is_pinned"])}) for row in rows]

    async def list_admission_history(self, province_code: str, keyword: str = "", admission_year: int | None = None, batch: str = "", target_rank: int | None = None, limit: int = 30) -> tuple[list[AdmissionHistoricalResult], int]:
        clauses = ["province_code=?", "data_status='official'"]
        values: list[Any] = [province_code.upper()]
        if keyword.strip():
            clauses.append("(university_name LIKE ? OR major_name LIKE ?)")
            pattern = f"%{keyword.strip()}%"
            values.extend([pattern, pattern])
        if admission_year is not None:
            clauses.append("admission_year=?")
            values.append(admission_year)
        if batch.strip():
            clauses.append("batch=?")
            values.append(batch.strip())
        rank_order_values: tuple[Any, ...] = ()
        order = "admission_year DESC, CASE batch WHEN '第一段' THEN 0 ELSE 1 END, min_rank ASC, source_row ASC"
        if target_rank is not None and not keyword.strip():
            window = max(5000, target_rank // 3)
            clauses.append("min_rank BETWEEN ? AND ?")
            values.extend([max(1, target_rank - window), target_rank + window])
            order = "ABS(min_rank-?) ASC, admission_year DESC, source_row ASC"
            rank_order_values = (target_rank,)
        where = " AND ".join(clauses)
        with self._session() as db:
            total = int(db.execute(f"SELECT count(*) FROM admission_historical_results WHERE {where}", tuple(values)).fetchone()[0])
            rows = db.execute(
                f"SELECT * FROM admission_historical_results WHERE {where} ORDER BY {order} LIMIT ?",
                (*values, *rank_order_values, max(1, min(limit, 100))),
            ).fetchall()
        return [AdmissionHistoricalResult(**dict(row)) for row in rows], total

    async def list_admission_sources(self, province_code: str) -> list[AdmissionDataSource]:
        with self._session() as db:
            rows = db.execute(
                "SELECT * FROM admission_source_documents WHERE province_code=? AND data_status='official' "
                "ORDER BY admission_year DESC, CASE batch WHEN '第一段' THEN 0 ELSE 1 END",
                (province_code.upper(),),
            ).fetchall()
        return [AdmissionDataSource(**dict(row)) for row in rows]

    async def list_admission_score_lines(self, province_code: str, admission_year: int | None = None) -> tuple[list[AdmissionScoreLineSource], list[AdmissionScoreLine]]:
        source_clause = "province_code=? AND data_status='official'"
        line_clause = "province_code=? AND data_status='official'"
        source_values: list[Any] = [province_code.upper()]
        line_values: list[Any] = [province_code.upper()]
        if admission_year is not None:
            source_clause += " AND admission_year=?"
            line_clause += " AND admission_year=?"
            source_values.append(admission_year)
            line_values.append(admission_year)
        with self._session() as db:
            source_rows = db.execute(
                f"SELECT * FROM admission_score_line_sources WHERE {source_clause} ORDER BY admission_year DESC",
                tuple(source_values),
            ).fetchall()
            line_rows = db.execute(
                f"SELECT * FROM admission_score_lines WHERE {line_clause} "
                "ORDER BY admission_year DESC, CASE line_type WHEN 'ordinary_first_section' THEN 0 WHEN 'ordinary_second_section' THEN 1 ELSE 2 END",
                tuple(line_values),
            ).fetchall()
        return (
            [AdmissionScoreLineSource(**dict(row)) for row in source_rows],
            [AdmissionScoreLine(**dict(row)) for row in line_rows],
        )

    async def list_admission_rank_table(self, province_code: str, admission_year: int | None = None, candidate_category: str = "", score: int | None = None, limit: int = 1000) -> tuple[list[AdmissionRankTableSource], list[AdmissionRankTableEntry]]:
        source_clause = "province_code=? AND data_status='official'"
        entry_clause = "province_code=? AND data_status='official'"
        source_values: list[Any] = [province_code.upper()]
        entry_values: list[Any] = [province_code.upper()]
        if admission_year is not None:
            source_clause += " AND admission_year=?"; entry_clause += " AND admission_year=?"
            source_values.append(admission_year); entry_values.append(admission_year)
        if candidate_category.strip():
            source_clause += " AND candidate_category=?"; entry_clause += " AND candidate_category=?"
            source_values.append(candidate_category.strip()); entry_values.append(candidate_category.strip())
        if score is not None:
            entry_clause += " AND score=?"; entry_values.append(score)
        with self._session() as db:
            sources = db.execute(f"SELECT * FROM admission_rank_table_sources WHERE {source_clause} ORDER BY admission_year DESC,candidate_category", tuple(source_values)).fetchall()
            entries = db.execute(f"SELECT * FROM admission_rank_table_entries WHERE {entry_clause} ORDER BY admission_year DESC,candidate_category,score DESC LIMIT ?", (*entry_values, max(1, min(limit, 5000)))).fetchall()
        return ([AdmissionRankTableSource(**dict(row)) for row in sources], [AdmissionRankTableEntry(**dict(row)) for row in entries])

    async def resolve_identity(self, provider: str, provider_subject: str, email: str = "", free_daily_limit: int = 20) -> str:
        timestamp = now().isoformat()
        with self._session() as db:
            row = db.execute(
                "SELECT user_id FROM account_identities WHERE provider=? AND provider_subject=?",
                (provider, provider_subject),
            ).fetchone()
            if row:
                user_id = row["user_id"]
                db.execute(
                    "UPDATE account_identities SET email=COALESCE(NULLIF(?,''),email),last_seen_at=? WHERE provider=? AND provider_subject=?",
                    (email, timestamp, provider, provider_subject),
                )
            else:
                user_id = provider_subject if provider in {"demo", "supabase"} else str(uuid4())
                db.execute(
                    "INSERT OR IGNORE INTO app_users(id,created_at,updated_at) VALUES(?,?,?)",
                    (user_id, timestamp, timestamp),
                )
                db.execute(
                    "INSERT INTO account_identities(id,user_id,provider,provider_subject,email,created_at,last_seen_at) VALUES(?,?,?,?,?,?,?)",
                    (str(uuid4()), user_id, provider, provider_subject, email or None, timestamp, timestamp),
                )
            db.execute(
                "INSERT OR IGNORE INTO entitlements(user_id,tier,status,ai_daily_message_limit,updated_at) VALUES(?,?,?,?,?)",
                (user_id, "free", "active", free_daily_limit, timestamp),
            )
        return user_id

    async def find_identity(self, provider: str, provider_subject: str) -> str | None:
        with self._session() as db:
            row = db.execute(
                "SELECT user_id FROM account_identities WHERE provider=? AND provider_subject=?",
                (provider, provider_subject),
            ).fetchone()
        return str(row["user_id"]) if row else None

    async def list_identities(self, user_id: str) -> list[AccountIdentity]:
        with self._session() as db:
            rows = db.execute(
                "SELECT provider,email FROM account_identities WHERE user_id=? ORDER BY created_at",
                (user_id,),
            ).fetchall()
        return [AccountIdentity(**dict(row)) for row in rows]

    async def get_entitlement(self, user_id: str, free_daily_limit: int = 20) -> MembershipEntitlement:
        timestamp = now().isoformat()
        today = now().date().isoformat()
        with self._session() as db:
            db.execute(
                "INSERT OR IGNORE INTO app_users(id,created_at,updated_at) VALUES(?,?,?)",
                (user_id, timestamp, timestamp),
            )
            db.execute(
                "INSERT OR IGNORE INTO entitlements(user_id,tier,status,ai_daily_message_limit,updated_at) VALUES(?,?,?,?,?)",
                (user_id, "free", "active", free_daily_limit, timestamp),
            )
            entitlement = db.execute("SELECT * FROM entitlements WHERE user_id=?", (user_id,)).fetchone()
            usage = db.execute(
                "SELECT message_count,input_tokens,output_tokens FROM ai_usage_daily WHERE user_id=? AND usage_date=?",
                (user_id, today),
            ).fetchone()
        used = int(usage["message_count"]) if usage else 0
        limit = int(entitlement["ai_daily_message_limit"])
        return MembershipEntitlement(
            tier=entitlement["tier"], status=entitlement["status"],
            ai_daily_message_limit=limit, ai_messages_used_today=used,
            ai_messages_remaining_today=max(limit - used, 0),
            ai_input_tokens_today=int(usage["input_tokens"]) if usage else 0,
            ai_output_tokens_today=int(usage["output_tokens"]) if usage else 0,
        )

    async def delete_account(self, user_id: str, current_provider: str, current_subject: str) -> None:
        del current_provider, current_subject
        with self._session() as db:
            if not db.execute("SELECT 1 FROM app_users WHERE id=?", (user_id,)).fetchone():
                raise LookupError("账号不存在或已经注销")
            # The local demo schema predates app_users foreign keys for business data,
            # so remove every user-owned root explicitly. Child rows cascade.
            for table in (
                "conversation_summaries", "student_memories", "memory_settings",
                "weekly_reviews", "study_tasks", "goals", "exams", "legal_consents",
                "conversations", "profiles",
            ):
                db.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM app_users WHERE id=?", (user_id,))

    async def get_legal_consent(self, user_id: str, current_policy_version: str) -> LegalConsentStatus:
        with self._session() as db:
            row = db.execute("SELECT * FROM legal_consents WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return LegalConsentStatus(
                accepted=False, current_policy_version=current_policy_version, requires_renewal=True,
            )
        accepted_documents = json.loads(row["accepted_documents"])
        return LegalConsentStatus(
            accepted=True,
            policy_version=row["policy_version"],
            age_group=row["age_group"],
            guardian_confirmed=bool(row["guardian_confirmed"]),
            ai_data_consent=bool(row["ai_data_consent"]),
            ai_data_consent_at=row["ai_data_consent_at"],
            accepted_documents=accepted_documents,
            accepted_at=row["accepted_at"],
            current_policy_version=current_policy_version,
            requires_renewal=row["policy_version"] != current_policy_version,
        )

    async def save_legal_consent(self, user_id: str, data: LegalConsentInput, current_policy_version: str) -> LegalConsentStatus:
        timestamp = now().isoformat()
        ai_consent_at = timestamp if data.ai_data_consent else None
        with self._session() as db:
            if not db.execute("SELECT 1 FROM app_users WHERE id=?", (user_id,)).fetchone():
                raise LookupError("账号不存在")
            db.execute(
                "INSERT INTO legal_consents(user_id,policy_version,age_group,guardian_confirmed,ai_data_consent,ai_data_consent_at,accepted_documents,accepted_at) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET policy_version=excluded.policy_version,age_group=excluded.age_group,guardian_confirmed=excluded.guardian_confirmed,ai_data_consent=excluded.ai_data_consent,ai_data_consent_at=excluded.ai_data_consent_at,accepted_documents=excluded.accepted_documents,accepted_at=excluded.accepted_at",
                (user_id, data.policy_version, data.age_group, int(data.guardian_confirmed), int(data.ai_data_consent), ai_consent_at, json.dumps(data.accepted_documents, ensure_ascii=False), timestamp),
            )
        return await self.get_legal_consent(user_id, current_policy_version)

    async def record_ai_usage(self, user_id: str, input_chars: int, output_chars: int, input_tokens: int = 0, output_tokens: int = 0) -> MembershipEntitlement:
        timestamp = now().isoformat()
        today = now().date().isoformat()
        with self._session() as db:
            db.execute(
                "INSERT INTO ai_usage_daily(user_id,usage_date,message_count,input_chars,output_chars,input_tokens,output_tokens,updated_at) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(user_id,usage_date) DO UPDATE SET message_count=message_count+1,input_chars=input_chars+excluded.input_chars,output_chars=output_chars+excluded.output_chars,input_tokens=input_tokens+excluded.input_tokens,output_tokens=output_tokens+excluded.output_tokens,updated_at=excluded.updated_at",
                (user_id, today, 1, max(input_chars, 0), max(output_chars, 0), max(input_tokens, 0), max(output_tokens, 0), timestamp),
            )
        return await self.get_entitlement(user_id)

    async def create_account_link_code(self, target_user_id: str, code_hash: str, expires_at: datetime) -> None:
        timestamp = now().isoformat()
        with self._session() as db:
            if not db.execute("SELECT 1 FROM app_users WHERE id=?", (target_user_id,)).fetchone():
                raise LookupError("账号不存在")
            db.execute("DELETE FROM account_link_codes WHERE expires_at<=? OR used_at IS NOT NULL", (timestamp,))
            db.execute(
                "INSERT INTO account_link_codes(id,target_user_id,code_hash,expires_at,created_at) VALUES(?,?,?,?,?)",
                (str(uuid4()), target_user_id, code_hash, expires_at.isoformat(), timestamp),
            )

    def _merge_accounts(self, db, target_user_id: str, source_user_id: str, timestamp: str) -> None:
        if not db.execute("SELECT 1 FROM app_users WHERE id=?", (target_user_id,)).fetchone():
            raise LookupError("目标账号不存在")
        if not db.execute("SELECT 1 FROM app_users WHERE id=?", (source_user_id,)).fetchone():
            raise LookupError("待合并账号不存在")

        target_profile = db.execute("SELECT * FROM profiles WHERE user_id=?", (target_user_id,)).fetchone()
        source_profile = db.execute("SELECT * FROM profiles WHERE user_id=?", (source_user_id,)).fetchone()
        if source_profile and target_profile:
            target_data = json.loads(target_profile["data"])
            source_data = json.loads(source_profile["data"])
            merged = dict(source_data)
            merged.update({key: value for key, value in target_data.items() if value not in (None, "", [])})
            db.execute(
                "UPDATE profiles SET data=?,updated_at=? WHERE user_id=?",
                (json.dumps(merged, ensure_ascii=False), timestamp, target_user_id),
            )
            db.execute("DELETE FROM profiles WHERE user_id=?", (source_user_id,))
        elif source_profile:
            db.execute("UPDATE profiles SET user_id=?,updated_at=? WHERE user_id=?", (target_user_id, timestamp, source_user_id))

        target_goal = db.execute("SELECT id FROM goals WHERE user_id=?", (target_user_id,)).fetchone()
        source_goal = db.execute("SELECT id FROM goals WHERE user_id=?", (source_user_id,)).fetchone()
        if source_goal and target_goal:
            db.execute("DELETE FROM goals WHERE id=?", (source_goal["id"],))
        elif source_goal:
            db.execute("UPDATE goals SET user_id=?,updated_at=? WHERE id=?", (target_user_id, timestamp, source_goal["id"]))

        for review in db.execute("SELECT * FROM weekly_reviews WHERE user_id=?", (source_user_id,)).fetchall():
            target_review = db.execute(
                "SELECT * FROM weekly_reviews WHERE user_id=? AND week_start=?",
                (target_user_id, review["week_start"]),
            ).fetchone()
            if target_review:
                db.execute(
                    "UPDATE weekly_reviews SET task_completion_rate=?,study_minutes=?,score_closeness=?,continuity=?,goal_achievement_index=? WHERE id=?",
                    (
                        max(target_review["task_completion_rate"], review["task_completion_rate"]),
                        max(target_review["study_minutes"], review["study_minutes"]),
                        max(target_review["score_closeness"], review["score_closeness"]),
                        max(target_review["continuity"], review["continuity"]),
                        max(target_review["goal_achievement_index"], review["goal_achievement_index"]),
                        target_review["id"],
                    ),
                )
                db.execute("DELETE FROM weekly_reviews WHERE id=?", (review["id"],))
            else:
                db.execute("UPDATE weekly_reviews SET user_id=? WHERE id=?", (target_user_id, review["id"]))

        target_setting = db.execute("SELECT enabled FROM memory_settings WHERE user_id=?", (target_user_id,)).fetchone()
        source_setting = db.execute("SELECT enabled FROM memory_settings WHERE user_id=?", (source_user_id,)).fetchone()
        if source_setting and target_setting:
            db.execute(
                "UPDATE memory_settings SET enabled=?,updated_at=? WHERE user_id=?",
                (int(bool(target_setting["enabled"]) and bool(source_setting["enabled"])), timestamp, target_user_id),
            )
            db.execute("DELETE FROM memory_settings WHERE user_id=?", (source_user_id,))
        elif source_setting:
            db.execute("UPDATE memory_settings SET user_id=?,updated_at=? WHERE user_id=?", (target_user_id, timestamp, source_user_id))

        for memory in db.execute("SELECT * FROM student_memories WHERE user_id=?", (source_user_id,)).fetchall():
            duplicate = db.execute(
                "SELECT * FROM student_memories WHERE user_id=? AND fingerprint=?",
                (target_user_id, memory["fingerprint"]),
            ).fetchone()
            if duplicate:
                db.execute(
                    "UPDATE student_memories SET importance=?,confidence=?,is_active=?,updated_at=? WHERE id=?",
                    (
                        max(duplicate["importance"], memory["importance"]),
                        max(duplicate["confidence"], memory["confidence"]),
                        max(duplicate["is_active"], memory["is_active"]),
                        timestamp, duplicate["id"],
                    ),
                )
                db.execute("DELETE FROM student_memories WHERE id=?", (memory["id"],))
            else:
                db.execute("UPDATE student_memories SET user_id=?,updated_at=? WHERE id=?", (target_user_id, timestamp, memory["id"]))

        target_entitlement = db.execute("SELECT * FROM entitlements WHERE user_id=?", (target_user_id,)).fetchone()
        source_entitlement = db.execute("SELECT * FROM entitlements WHERE user_id=?", (source_user_id,)).fetchone()
        if source_entitlement and target_entitlement:
            tier_rank = {"free": 0, "plus": 1, "pro": 2}
            tier = max((target_entitlement["tier"], source_entitlement["tier"]), key=lambda item: tier_rank.get(item, 0))
            status = "active" if "active" in {target_entitlement["status"], source_entitlement["status"]} else target_entitlement["status"]
            db.execute(
                "UPDATE entitlements SET tier=?,status=?,ai_daily_message_limit=?,updated_at=? WHERE user_id=?",
                (tier, status, max(target_entitlement["ai_daily_message_limit"], source_entitlement["ai_daily_message_limit"]), timestamp, target_user_id),
            )
            db.execute("DELETE FROM entitlements WHERE user_id=?", (source_user_id,))
        elif source_entitlement:
            db.execute("UPDATE entitlements SET user_id=?,updated_at=? WHERE user_id=?", (target_user_id, timestamp, source_user_id))

        for usage in db.execute("SELECT * FROM ai_usage_daily WHERE user_id=?", (source_user_id,)).fetchall():
            db.execute(
                "INSERT INTO ai_usage_daily(user_id,usage_date,message_count,input_chars,output_chars,input_tokens,output_tokens,updated_at) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(user_id,usage_date) DO UPDATE SET message_count=message_count+excluded.message_count,input_chars=input_chars+excluded.input_chars,output_chars=output_chars+excluded.output_chars,input_tokens=input_tokens+excluded.input_tokens,output_tokens=output_tokens+excluded.output_tokens,updated_at=excluded.updated_at",
                (target_user_id, usage["usage_date"], usage["message_count"], usage["input_chars"], usage["output_chars"], usage["input_tokens"], usage["output_tokens"], timestamp),
            )
        db.execute("DELETE FROM ai_usage_daily WHERE user_id=?", (source_user_id,))

        for table in ("conversations", "exams", "study_tasks", "conversation_summaries", "content_reports"):
            db.execute(f"UPDATE {table} SET user_id=? WHERE user_id=?", (target_user_id, source_user_id))
        db.execute("UPDATE account_identities SET user_id=?,last_seen_at=? WHERE user_id=?", (target_user_id, timestamp, source_user_id))
        db.execute("UPDATE account_link_codes SET target_user_id=? WHERE target_user_id=?", (target_user_id, source_user_id))
        db.execute("DELETE FROM app_users WHERE id=?", (source_user_id,))

    async def claim_account_link_code(self, source_user_id: str, code_hash: str) -> str:
        timestamp = now().isoformat()
        with self._session() as db:
            row = db.execute(
                "SELECT id,target_user_id FROM account_link_codes WHERE code_hash=? AND used_at IS NULL AND expires_at>?",
                (code_hash, timestamp),
            ).fetchone()
            if not row:
                raise LookupError("绑定码无效或已过期")
            target_user_id = row["target_user_id"]
            if target_user_id == source_user_id:
                raise ValueError("不能绑定同一个账号")
            updated = db.execute(
                "UPDATE account_link_codes SET used_at=? WHERE id=? AND used_at IS NULL",
                (timestamp, row["id"]),
            )
            if updated.rowcount != 1:
                raise LookupError("绑定码已被使用")
            self._merge_accounts(db, target_user_id, source_user_id, timestamp)
        return target_user_id

    async def upsert_profile(self, user_id: str, data: ProfileInput) -> Profile:
        timestamp = now(); payload = data.model_dump_json(exclude_none=True)
        with self._session() as db:
            row = db.execute("SELECT id, created_at FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
            profile_id, created = (row["id"], row["created_at"]) if row else (str(uuid4()), timestamp.isoformat())
            db.execute("INSERT INTO profiles(id,user_id,data,created_at,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at", (profile_id, user_id, payload, created, timestamp.isoformat()))
        return Profile(id=profile_id, user_id=user_id, created_at=created, updated_at=timestamp, **data.model_dump())

    async def get_profile(self, user_id: str) -> Profile | None:
        with self._session() as db: row = db.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
        return Profile(id=row["id"], user_id=user_id, created_at=row["created_at"], updated_at=row["updated_at"], **json.loads(row["data"])) if row else None

    async def get_or_create_conversation(self, user_id: str) -> tuple[str, str]:
        with self._session() as db:
            row = db.execute("SELECT id,title FROM conversations WHERE user_id=? ORDER BY updated_at DESC LIMIT 1", (user_id,)).fetchone()
            if row: return row["id"], row["title"]
            conversation_id = str(uuid4()); timestamp = now().isoformat(); title = "和我的 Tutor 聊聊"
            db.execute("INSERT INTO conversations VALUES(?,?,?,?,?)", (conversation_id, user_id, title, timestamp, timestamp))
        return conversation_id, title

    def _owned(self, db, user_id: str, conversation_id: str) -> bool:
        return db.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?", (conversation_id, user_id)).fetchone() is not None

    async def list_messages(self, user_id: str, conversation_id: str) -> list[Message]:
        with self._session() as db:
            if not self._owned(db, user_id, conversation_id): return []
            rows = db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (conversation_id,)).fetchall()
        return [Message(**dict(row)) for row in rows]

    async def list_recent_messages(self, user_id: str, conversation_id: str, limit: int = 8) -> list[Message]:
        with self._session() as db:
            if not self._owned(db, user_id, conversation_id): return []
            rows = db.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [Message(**dict(row)) for row in reversed(rows)]

    async def add_message(self, user_id: str, conversation_id: str, role: str, content: str) -> Message:
        with self._session() as db:
            if not self._owned(db, user_id, conversation_id): raise PermissionError("conversation does not belong to user")
            message = Message(id=str(uuid4()), role=role, content=content, created_at=now())
            db.execute("INSERT INTO messages VALUES(?,?,?,?,?)", (message.id, conversation_id, role, content, message.created_at.isoformat()))
            db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (message.created_at.isoformat(), conversation_id))
        return message

    async def create_content_report(self, user_id: str, data: ContentReportInput) -> ContentReport:
        with self._session() as db:
            owned = db.execute(
                "SELECT m.id FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE m.id=? AND m.role='assistant' AND c.user_id=?",
                (data.message_id, user_id),
            ).fetchone()
            if not owned:
                raise LookupError("可举报的 AI 回答不存在")
            report = ContentReport(
                id=str(uuid4()), user_id=user_id, message_id=data.message_id,
                reason=data.reason, detail=data.detail, created_at=now(),
            )
            db.execute(
                "INSERT INTO content_reports(id,user_id,message_id,reason,detail,status,resolution_message,reviewed_at,resolved_at,created_at) VALUES(?,?,?,?,?,'pending',NULL,NULL,NULL,?) ON CONFLICT(user_id,message_id) DO UPDATE SET reason=excluded.reason,detail=excluded.detail,status='pending',resolution_message=NULL,reviewed_at=NULL,resolved_at=NULL,created_at=excluded.created_at",
                (report.id, user_id, report.message_id, report.reason, report.detail, report.created_at.isoformat()),
            )
            row = db.execute("SELECT * FROM content_reports WHERE user_id=? AND message_id=?", (user_id, data.message_id)).fetchone()
        return ContentReport(**dict(row))

    async def list_content_reports(self, user_id: str, limit: int = 1_000) -> list[ContentReport]:
        with self._session() as db:
            rows = db.execute(
                "SELECT * FROM content_reports WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [ContentReport(**dict(row)) for row in rows]

    async def list_content_reports_for_operations(self, report_status: ContentReportStatus | None = None, limit: int = 100) -> list[OperationsContentReport]:
        where = "WHERE r.status=?" if report_status else ""
        parameters: tuple[Any, ...] = (report_status, limit) if report_status else (limit,)
        with self._session() as db:
            rows = db.execute(
                f"SELECT r.*,m.content AS reported_content,m.created_at AS reported_content_created_at FROM content_reports r JOIN messages m ON m.id=r.message_id {where} ORDER BY r.created_at ASC LIMIT ?",
                parameters,
            ).fetchall()
        return [OperationsContentReport(**dict(row)) for row in rows]

    async def review_content_report(self, report_id: str, data: ContentReportReviewInput) -> OperationsContentReport:
        timestamp = now().isoformat()
        with self._session() as db:
            current = db.execute("SELECT status FROM content_reports WHERE id=?", (report_id,)).fetchone()
            if not current:
                raise LookupError("举报记录不存在")
            if current["status"] == "resolved":
                raise ValueError("已完成的举报不能再次修改；用户重新提交后可重新进入待处理队列")
            db.execute(
                "UPDATE content_reports SET status=?,resolution_message=?,reviewed_at=?,resolved_at=? WHERE id=?",
                (data.status, data.resolution_message, timestamp, timestamp if data.status == "resolved" else None, report_id),
            )
            row = db.execute(
                "SELECT r.*,m.content AS reported_content,m.created_at AS reported_content_created_at FROM content_reports r JOIN messages m ON m.id=r.message_id WHERE r.id=?",
                (report_id,),
            ).fetchone()
        return OperationsContentReport(**dict(row))

    async def create_exam(self, user_id: str, data: ExamInput) -> ExamRecord:
        exam_id = str(uuid4()); created = now()
        with self._session() as db:
            db.execute("INSERT INTO exams VALUES(?,?,?,?,?,?,?,?)", (exam_id, user_id, data.exam_name, data.exam_date.isoformat(), data.total_score, data.rank, data.total_students, created.isoformat()))
            subjects = []
            for item in data.subjects:
                score = SubjectScore(id=str(uuid4()), **item.model_dump())
                db.execute("INSERT INTO subject_scores VALUES(?,?,?,?,?)", (score.id, exam_id, score.subject, score.score, score.full_score))
                subjects.append(score)
        return ExamRecord(id=exam_id, user_id=user_id, exam_name=data.exam_name, exam_date=data.exam_date, total_score=data.total_score, rank=data.rank, total_students=data.total_students, subjects=subjects, created_at=created)

    async def list_exams(self, user_id: str, limit: int = 10) -> list[ExamRecord]:
        with self._session() as db:
            rows = db.execute("SELECT * FROM exams WHERE user_id=? ORDER BY exam_date DESC, created_at DESC LIMIT ?", (user_id, limit)).fetchall()
            result = []
            for row in rows:
                scores = db.execute("SELECT id,subject,score,full_score FROM subject_scores WHERE exam_id=? ORDER BY subject", (row["id"],)).fetchall()
                result.append(ExamRecord(id=row["id"], user_id=user_id, exam_name=row["exam_name"], exam_date=row["exam_date"], total_score=row["total_score"], rank=row["rank"], total_students=row["total_students"], subjects=[SubjectScore(**dict(item)) for item in scores], created_at=row["created_at"]))
        return result

    async def upsert_goal(self, user_id: str, data: GoalInput) -> LearningGoal:
        timestamp = now()
        with self._session() as db:
            row = db.execute("SELECT id,created_at FROM goals WHERE user_id=?", (user_id,)).fetchone()
            goal_id, created = (row["id"], row["created_at"]) if row else (str(uuid4()), timestamp.isoformat())
            db.execute("INSERT INTO goals VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET title=excluded.title,target_university=excluded.target_university,target_major=excluded.target_major,target_total_score=excluded.target_total_score,target_rank=excluded.target_rank,target_date=excluded.target_date,status='in_progress',updated_at=excluded.updated_at", (goal_id, user_id, data.title, data.target_university, data.target_major, data.target_total_score, data.target_rank, data.target_date.isoformat() if data.target_date else None, "in_progress", created, timestamp.isoformat()))
            db.execute("DELETE FROM subject_targets WHERE goal_id=?", (goal_id,))
            targets = []
            for item in data.subject_targets:
                target = SubjectTarget(id=str(uuid4()), **item.model_dump())
                db.execute("INSERT INTO subject_targets VALUES(?,?,?,?,?)", (target.id, goal_id, target.subject, target.target_score, target.full_score))
                targets.append(target)
        return LearningGoal(id=goal_id, user_id=user_id, status="in_progress", subject_targets=targets, created_at=created, updated_at=timestamp, **data.model_dump(exclude={"subject_targets"}))

    async def get_goal(self, user_id: str) -> LearningGoal | None:
        with self._session() as db:
            row = db.execute("SELECT * FROM goals WHERE user_id=?", (user_id,)).fetchone()
            if not row: return None
            targets = db.execute("SELECT id,subject,target_score,full_score FROM subject_targets WHERE goal_id=? ORDER BY subject", (row["id"],)).fetchall()
        return LearningGoal(id=row["id"], user_id=user_id, title=row["title"], target_university=row["target_university"], target_major=row["target_major"], target_total_score=row["target_total_score"], target_rank=row["target_rank"], target_date=row["target_date"], status=row["status"], subject_targets=[SubjectTarget(**dict(item)) for item in targets], created_at=row["created_at"], updated_at=row["updated_at"])

    async def replace_plan(self, user_id: str, start, end, tasks: list[dict]) -> list[StudyTask]:
        with self._session() as db:
            db.execute("DELETE FROM study_tasks WHERE user_id=? AND scheduled_date BETWEEN ? AND ? AND status!='completed'", (user_id, start.isoformat(), end.isoformat()))
            existing = {(row["scheduled_date"], row["subject"]) for row in db.execute("SELECT scheduled_date,subject FROM study_tasks WHERE user_id=? AND scheduled_date BETWEEN ? AND ?", (user_id, start.isoformat(), end.isoformat())).fetchall()}
            for item in tasks:
                key = (item["scheduled_date"].isoformat(), item["subject"])
                if key in existing: continue
                db.execute("INSERT INTO study_tasks(id,user_id,title,subject,knowledge_point,content,scheduled_date,estimated_minutes,status,source_reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (str(uuid4()), user_id, item["title"], item["subject"], item.get("knowledge_point"), item["content"], key[0], item["estimated_minutes"], "pending", item["source_reason"], now().isoformat()))
        return await self.list_tasks(user_id, start, end)

    async def list_tasks(self, user_id: str, start, end) -> list[StudyTask]:
        with self._session() as db:
            rows = db.execute("SELECT * FROM study_tasks WHERE user_id=? AND scheduled_date BETWEEN ? AND ? ORDER BY scheduled_date,subject", (user_id, start.isoformat(), end.isoformat())).fetchall()
        return [StudyTask(**dict(row)) for row in rows]

    async def update_task(self, user_id: str, task_id: str, data: TaskUpdate) -> StudyTask:
        changes = data.model_dump(exclude_unset=True, exclude_none=True, mode="json")
        if not changes:
            raise ValueError("at least one task field must be provided")
        if "status" in changes:
            changes["completed_at"] = now().isoformat() if changes["status"] == "completed" else None
        with self._session() as db:
            row = db.execute("SELECT 1 FROM study_tasks WHERE id=? AND user_id=?", (task_id, user_id)).fetchone()
            if not row: raise LookupError("学习任务不存在")
            assignments = ",".join(f"{field}=?" for field in changes)
            db.execute(
                f"UPDATE study_tasks SET {assignments} WHERE id=? AND user_id=?",
                (*changes.values(), task_id, user_id),
            )
            row = db.execute("SELECT * FROM study_tasks WHERE id=?", (task_id,)).fetchone()
        return StudyTask(**dict(row))

    async def save_review(self, user_id: str, week_start, dashboard: LearningDashboard, summary: str) -> WeeklyReview:
        review = WeeklyReview(id=str(uuid4()), user_id=user_id, week_start=week_start, task_completion_rate=dashboard.task_completion_rate, study_minutes=dashboard.total_study_minutes, score_closeness=dashboard.score_closeness, continuity=dashboard.continuity, goal_achievement_index=dashboard.goal_achievement_index, summary=summary, created_at=now())
        with self._session() as db:
            db.execute("INSERT INTO weekly_reviews VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id,week_start) DO UPDATE SET task_completion_rate=excluded.task_completion_rate,study_minutes=excluded.study_minutes,score_closeness=excluded.score_closeness,continuity=excluded.continuity,goal_achievement_index=excluded.goal_achievement_index,summary=excluded.summary,created_at=excluded.created_at", (review.id, user_id, week_start.isoformat(), review.task_completion_rate, review.study_minutes, review.score_closeness, review.continuity, review.goal_achievement_index, summary, review.created_at.isoformat()))
            row = db.execute("SELECT * FROM weekly_reviews WHERE user_id=? AND week_start=?", (user_id, week_start.isoformat())).fetchone()
        return WeeklyReview(**dict(row))

    async def list_reviews(self, user_id: str, limit: int = 12) -> list[WeeklyReview]:
        with self._session() as db:
            rows = db.execute(
                "SELECT * FROM weekly_reviews WHERE user_id=? ORDER BY week_start DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [WeeklyReview(**dict(row)) for row in rows]

    async def get_memory_enabled(self, user_id: str) -> bool:
        with self._session() as db:
            row = db.execute("SELECT enabled FROM memory_settings WHERE user_id=?", (user_id,)).fetchone()
        return bool(row["enabled"]) if row else True

    async def set_memory_enabled(self, user_id: str, enabled: bool) -> bool:
        timestamp = now().isoformat()
        with self._session() as db:
            db.execute(
                "INSERT INTO memory_settings(user_id,enabled,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,updated_at=excluded.updated_at",
                (user_id, int(enabled), timestamp),
            )
        return enabled

    async def list_memories(self, user_id: str, limit: int = 50) -> list[StudentMemory]:
        timestamp = now().isoformat()
        with self._session() as db:
            rows = db.execute(
                "SELECT id,user_id,memory_type,subject,content,importance,confidence,source_conversation_id,"
                "source_message_id,created_at,updated_at,expires_at FROM student_memories "
                "WHERE user_id=? AND is_active=1 AND (expires_at IS NULL OR expires_at>?) "
                "ORDER BY importance DESC,updated_at DESC LIMIT ?",
                (user_id, timestamp, limit),
            ).fetchall()
        return [StudentMemory(**dict(row)) for row in rows]

    async def upsert_memory(self, user_id: str, data: MemoryCandidate, conversation_id: str | None, source_message_id: str | None) -> StudentMemory:
        timestamp = now().isoformat()
        fingerprint = memory_fingerprint(data)
        memory_id = str(uuid4())
        with self._session() as db:
            db.execute(
                "INSERT INTO student_memories(id,user_id,memory_type,subject,content,importance,confidence,"
                "source_conversation_id,source_message_id,fingerprint,is_active,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,1,?,?) ON CONFLICT(user_id,fingerprint) DO UPDATE SET "
                "importance=max(student_memories.importance,excluded.importance),"
                "confidence=max(student_memories.confidence,excluded.confidence),"
                "source_conversation_id=coalesce(excluded.source_conversation_id,student_memories.source_conversation_id),"
                "source_message_id=coalesce(excluded.source_message_id,student_memories.source_message_id),"
                "updated_at=excluded.updated_at",
                (memory_id, user_id, data.memory_type, data.subject, data.content, data.importance,
                 data.confidence, conversation_id, source_message_id, fingerprint, timestamp, timestamp),
            )
            row = db.execute(
                "SELECT id,user_id,memory_type,subject,content,importance,confidence,source_conversation_id,"
                "source_message_id,created_at,updated_at,expires_at FROM student_memories "
                "WHERE user_id=? AND fingerprint=?",
                (user_id, fingerprint),
            ).fetchone()
        return StudentMemory(**dict(row))

    async def delete_memory(self, user_id: str, memory_id: str) -> bool:
        with self._session() as db:
            cursor = db.execute(
                "UPDATE student_memories SET content='已删除',subject=NULL,importance=1,confidence=0,"
                "source_conversation_id=NULL,source_message_id=NULL,is_active=0,updated_at=? WHERE id=? AND user_id=?",
                (now().isoformat(), memory_id, user_id),
            )
        return cursor.rowcount > 0

    async def clear_memories(self, user_id: str) -> None:
        with self._session() as db:
            timestamp = now().isoformat()
            db.execute(
                "UPDATE student_memories SET content='已删除',subject=NULL,importance=1,confidence=0,"
                "source_conversation_id=NULL,source_message_id=NULL,is_active=0,updated_at=? WHERE user_id=?",
                (timestamp, user_id),
            )
            db.execute("DELETE FROM conversation_summaries WHERE user_id=?", (user_id,))
            conversations = db.execute("SELECT id FROM conversations WHERE user_id=?", (user_id,)).fetchall()
            for conversation in conversations:
                count = db.execute("SELECT count(*) AS total FROM messages WHERE conversation_id=?", (conversation["id"],)).fetchone()["total"]
                db.execute(
                    "INSERT INTO conversation_summaries(conversation_id,user_id,summary,processed_message_count,updated_at) VALUES(?,?,?,?,?)",
                    (conversation["id"], user_id, "", count, timestamp),
                )

    async def get_conversation_summary(self, user_id: str, conversation_id: str) -> ConversationSummary | None:
        with self._session() as db:
            if not self._owned(db, user_id, conversation_id): return None
            row = db.execute(
                "SELECT conversation_id,summary,processed_message_count,updated_at FROM conversation_summaries "
                "WHERE conversation_id=? AND user_id=?",
                (conversation_id, user_id),
            ).fetchone()
        return ConversationSummary(**dict(row)) if row else None

    async def save_conversation_summary(self, user_id: str, conversation_id: str, summary: str, processed_message_count: int) -> ConversationSummary:
        timestamp = now().isoformat()
        with self._session() as db:
            if not self._owned(db, user_id, conversation_id):
                raise PermissionError("conversation does not belong to user")
            db.execute(
                "INSERT INTO conversation_summaries(conversation_id,user_id,summary,processed_message_count,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(conversation_id) DO UPDATE SET summary=excluded.summary,"
                "processed_message_count=excluded.processed_message_count,updated_at=excluded.updated_at",
                (conversation_id, user_id, summary, processed_message_count, timestamp),
            )
        return ConversationSummary(
            conversation_id=conversation_id, summary=summary,
            processed_message_count=processed_message_count, updated_at=timestamp,
        )


class SupabaseRepository(Repository):
    def __init__(self, url: str, service_key: str):
        self.project_base = url.rstrip("/")
        self.base = f"{self.project_base}/rest/v1"
        self.service_key = service_key
        self.headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}", "Content-Type": "application/json"}

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.request(method, f"{self.base}{path}", headers={**self.headers, **kwargs.pop("headers", {})}, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else None

    async def check_connection(self) -> None:
        try:
            await self._request("GET", "/ai_usage_daily?select=input_tokens,output_tokens&limit=1")
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {400, 404}:
                raise RepositorySchemaError("required V0.44 migration is missing") from None
            raise

    async def _request_with_count(self, path: str, limit: int) -> tuple[list[dict[str, Any]], int]:
        headers = {**self.headers, "Prefer": "count=exact", "Range": f"0-{max(0, limit - 1)}"}
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(f"{self.base}{path}", headers=headers)
        response.raise_for_status()
        content_range = response.headers.get("content-range", "*/0")
        total_text = content_range.rsplit("/", 1)[-1]
        rows = response.json() if response.content else []
        return rows, int(total_text) if total_text.isdigit() else len(rows)

    async def resolve_identity(self, provider: str, provider_subject: str, email: str = "", free_daily_limit: int = 20) -> str:
        encoded_subject = quote(provider_subject, safe="")
        rows = await self._request(
            "GET", f"/account_identities?provider=eq.{provider}&provider_subject=eq.{encoded_subject}&select=user_id&limit=1",
        )
        if rows:
            user_id = rows[0]["user_id"]
            await self._request(
                "PATCH", f"/account_identities?provider=eq.{provider}&provider_subject=eq.{encoded_subject}",
                json={"last_seen_at": now().isoformat(), **({"email": email} if email else {})},
            )
        else:
            user_id = provider_subject if provider == "supabase" else str(uuid4())
            await self._request(
                "POST", "/app_users?on_conflict=id", json={"id": user_id},
                headers={"Prefer": "resolution=ignore-duplicates,return=minimal"},
            )
            await self._request(
                "POST", "/account_identities", json={
                    "user_id": user_id, "provider": provider,
                    "provider_subject": provider_subject, "email": email or None,
                }, headers={"Prefer": "return=minimal"},
            )
        await self._request(
            "POST", "/entitlements?on_conflict=user_id", json={
                "user_id": user_id, "tier": "free", "status": "active",
                "ai_daily_message_limit": free_daily_limit,
            }, headers={"Prefer": "resolution=ignore-duplicates,return=minimal"},
        )
        return user_id

    async def find_identity(self, provider: str, provider_subject: str) -> str | None:
        encoded_subject = quote(provider_subject, safe="")
        timestamp = now().isoformat()
        rows = await self._request(
            "GET", f"/account_identities?provider=eq.{provider}&provider_subject=eq.{encoded_subject}&select=user_id&limit=1",
        )
        return str(rows[0]["user_id"]) if rows else None

    async def list_identities(self, user_id: str) -> list[AccountIdentity]:
        rows = await self._request(
            "GET", f"/account_identities?user_id=eq.{user_id}&select=provider,email&order=created_at.asc",
        )
        return [AccountIdentity(**row) for row in rows]

    async def get_entitlement(self, user_id: str, free_daily_limit: int = 20) -> MembershipEntitlement:
        rows = await self._request(
            "GET", f"/entitlements?user_id=eq.{user_id}&select=tier,status,ai_daily_message_limit&limit=1",
        )
        if not rows:
            await self._request(
                "POST", "/entitlements", json={
                    "user_id": user_id, "tier": "free", "status": "active",
                    "ai_daily_message_limit": free_daily_limit,
                }, headers={"Prefer": "return=minimal"},
            )
            rows = [{"tier": "free", "status": "active", "ai_daily_message_limit": free_daily_limit}]
        usage = await self._request(
            "GET", f"/ai_usage_daily?user_id=eq.{user_id}&usage_date=eq.{now().date().isoformat()}&select=message_count,input_tokens,output_tokens&limit=1",
        )
        used = int(usage[0]["message_count"]) if usage else 0
        limit = int(rows[0]["ai_daily_message_limit"])
        return MembershipEntitlement(
            tier=rows[0]["tier"], status=rows[0]["status"],
            ai_daily_message_limit=limit, ai_messages_used_today=used,
            ai_messages_remaining_today=max(limit - used, 0),
            ai_input_tokens_today=int(usage[0]["input_tokens"]) if usage else 0,
            ai_output_tokens_today=int(usage[0]["output_tokens"]) if usage else 0,
        )

    async def delete_account(self, user_id: str, current_provider: str, current_subject: str) -> None:
        identities = await self._request(
            "GET", f"/account_identities?user_id=eq.{user_id}&select=provider,provider_subject",
        )
        auth_subjects = [
            str(identity["provider_subject"])
            for identity in identities
            if identity["provider"] == "supabase"
        ]
        auth_subjects.sort(key=lambda subject: subject == current_subject and current_provider == "supabase")

        async def delete_auth_users() -> None:
            async with httpx.AsyncClient(timeout=10) as client:
                for subject in auth_subjects:
                    response = await client.delete(
                        f"{self.project_base}/auth/v1/admin/users/{quote(subject, safe='')}",
                        headers=self.headers,
                    )
                    if response.status_code != 404:
                        response.raise_for_status()

        # Preserve a usable retry credential across the two remote operations.
        # A WeChat session survives Auth cleanup, while a Supabase access token
        # survives public-data cleanup until its Auth user is deleted.
        if current_provider != "supabase":
            await delete_auth_users()
        rows = await self._request(
            "DELETE", f"/app_users?id=eq.{user_id}",
            headers={"Prefer": "return=representation"},
        )
        if not rows:
            raise LookupError("账号不存在或已经注销")
        if current_provider == "supabase":
            await delete_auth_users()

    async def get_legal_consent(self, user_id: str, current_policy_version: str) -> LegalConsentStatus:
        rows = await self._request(
            "GET", f"/legal_consents?user_id=eq.{user_id}&select=policy_version,age_group,guardian_confirmed,ai_data_consent,ai_data_consent_at,accepted_documents,accepted_at&limit=1",
        )
        if not rows:
            return LegalConsentStatus(
                accepted=False, current_policy_version=current_policy_version, requires_renewal=True,
            )
        row = rows[0]
        return LegalConsentStatus(
            accepted=True,
            policy_version=row["policy_version"],
            age_group=row["age_group"],
            guardian_confirmed=bool(row["guardian_confirmed"]),
            ai_data_consent=bool(row["ai_data_consent"]),
            ai_data_consent_at=row.get("ai_data_consent_at"),
            accepted_documents=row["accepted_documents"],
            accepted_at=row["accepted_at"],
            current_policy_version=current_policy_version,
            requires_renewal=row["policy_version"] != current_policy_version,
        )

    async def save_legal_consent(self, user_id: str, data: LegalConsentInput, current_policy_version: str) -> LegalConsentStatus:
        await self._request(
            "POST", "/legal_consents?on_conflict=user_id",
            json={
                "user_id": user_id,
                "policy_version": data.policy_version,
                "age_group": data.age_group,
                "guardian_confirmed": data.guardian_confirmed,
                "ai_data_consent": data.ai_data_consent,
                "ai_data_consent_at": now().isoformat() if data.ai_data_consent else None,
                "accepted_documents": data.accepted_documents,
                "accepted_at": now().isoformat(),
            },
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        return await self.get_legal_consent(user_id, current_policy_version)

    async def record_ai_usage(self, user_id: str, input_chars: int, output_chars: int, input_tokens: int = 0, output_tokens: int = 0) -> MembershipEntitlement:
        await self._request(
            "POST", "/rpc/record_ai_usage", json={
                "p_user_id": user_id, "p_input_chars": max(input_chars, 0),
                "p_output_chars": max(output_chars, 0),
                "p_input_tokens": max(input_tokens, 0), "p_output_tokens": max(output_tokens, 0),
            }, headers={"Prefer": "return=minimal"},
        )
        return await self.get_entitlement(user_id)

    async def create_account_link_code(self, target_user_id: str, code_hash: str, expires_at: datetime) -> None:
        await self._request(
            "POST", "/account_link_codes", json={
                "target_user_id": target_user_id, "code_hash": code_hash,
                "expires_at": expires_at.isoformat(),
            }, headers={"Prefer": "return=minimal"},
        )

    async def claim_account_link_code(self, source_user_id: str, code_hash: str) -> str:
        try:
            target_user_id = await self._request(
                "POST", "/rpc/claim_account_link_code", json={
                    "p_source_user_id": source_user_id, "p_code_hash": code_hash,
                },
            )
        except httpx.HTTPStatusError as exc:
            raise LookupError("绑定码无效、已过期或已被使用") from exc
        return str(target_user_id)

    async def list_admission_programs(self, province_code: str, admission_year: int, keyword: str = "", limit: int = 100) -> list[AdmissionProgram]:
        path = (
            f"/admission_programs?province_code=eq.{quote(province_code.upper(), safe='')}"
            f"&admission_year=eq.{admission_year}&select=*&order=min_rank.asc&limit={max(1, min(limit, 500))}"
        )
        if keyword.strip():
            encoded = quote(f"*{keyword.strip()}*", safe="*")
            path += f"&or=(university_name.ilike.{encoded},major_name.ilike.{encoded})"
        rows = await self._request("GET", path)
        return [AdmissionProgram(**row) for row in rows]

    async def list_admission_articles(self, province_code: str | None = None, category: str = "", limit: int = 30) -> list[AdmissionArticle]:
        path = f"/admission_articles?data_status=neq.expired&select=*&order=is_pinned.desc,published_at.desc&limit={max(1, min(limit, 100))}"
        if province_code:
            path += f"&or=(province_code.eq.{quote(province_code.upper(), safe='')},province_code.is.null)"
        if category and category != "全部":
            path += f"&category=eq.{quote(category, safe='')}"
        rows = await self._request("GET", path)
        return [AdmissionArticle(**row) for row in rows]

    async def list_admission_history(self, province_code: str, keyword: str = "", admission_year: int | None = None, batch: str = "", target_rank: int | None = None, limit: int = 30) -> tuple[list[AdmissionHistoricalResult], int]:
        path = (
            f"/admission_historical_results?province_code=eq.{quote(province_code.upper(), safe='')}"
            "&data_status=eq.official&select=*&order=admission_year.desc,min_rank.asc.nullslast,source_row.asc"
        )
        if keyword.strip():
            encoded = quote(f"*{keyword.strip()}*", safe="*")
            path += f"&or=(university_name.ilike.{encoded},major_name.ilike.{encoded})"
        if admission_year is not None:
            path += f"&admission_year=eq.{admission_year}"
        if batch.strip():
            path += f"&batch=eq.{quote(batch.strip(), safe='')}"
        if target_rank is not None and not keyword.strip():
            window = max(5000, target_rank // 3)
            path += f"&min_rank=gte.{max(1, target_rank - window)}&min_rank=lte.{target_rank + window}"
        rows, total = await self._request_with_count(path, max(1, min(limit, 100)))
        return [AdmissionHistoricalResult(**row) for row in rows], total

    async def list_admission_sources(self, province_code: str) -> list[AdmissionDataSource]:
        rows = await self._request(
            "GET", f"/admission_source_documents?province_code=eq.{quote(province_code.upper(), safe='')}"
            "&data_status=eq.official&select=*&order=admission_year.desc,batch.asc",
        )
        return [AdmissionDataSource(**row) for row in rows]

    async def list_admission_score_lines(self, province_code: str, admission_year: int | None = None) -> tuple[list[AdmissionScoreLineSource], list[AdmissionScoreLine]]:
        province = quote(province_code.upper(), safe="")
        year_filter = f"&admission_year=eq.{admission_year}" if admission_year is not None else ""
        source_rows = await self._request(
            "GET", f"/admission_score_line_sources?province_code=eq.{province}&data_status=eq.official"
            f"{year_filter}&select=*&order=admission_year.desc",
        )
        line_rows = await self._request(
            "GET", f"/admission_score_lines?province_code=eq.{province}&data_status=eq.official"
            f"{year_filter}&select=*&order=admission_year.desc,line_type.asc",
        )
        return (
            [AdmissionScoreLineSource(**row) for row in source_rows],
            [AdmissionScoreLine(**row) for row in line_rows],
        )

    async def list_admission_rank_table(self, province_code: str, admission_year: int | None = None, candidate_category: str = "", score: int | None = None, limit: int = 1000) -> tuple[list[AdmissionRankTableSource], list[AdmissionRankTableEntry]]:
        province = quote(province_code.upper(), safe="")
        filters = f"province_code=eq.{province}&data_status=eq.official"
        if admission_year is not None:
            filters += f"&admission_year=eq.{admission_year}"
        if candidate_category.strip():
            filters += f"&candidate_category=eq.{quote(candidate_category.strip(), safe='')}"
        source_rows = await self._request(
            "GET", f"/admission_rank_table_sources?{filters}&select=*&order=admission_year.desc,candidate_category.asc",
        )
        entry_filters = filters + (f"&score=eq.{score}" if score is not None else "")
        entry_rows = await self._request(
            "GET", f"/admission_rank_table_entries?{entry_filters}&select=*&order=admission_year.desc,candidate_category.asc,score.desc&limit={max(1, min(limit, 5000))}",
        )
        return (
            [AdmissionRankTableSource(**row) for row in source_rows],
            [AdmissionRankTableEntry(**row) for row in entry_rows],
        )

    async def upsert_profile(self, user_id: str, data: ProfileInput) -> Profile:
        rows = await self._request("POST", "/profiles?on_conflict=user_id", json={"user_id": user_id, **data.model_dump(exclude_none=True)}, headers={"Prefer": "resolution=merge-duplicates,return=representation"})
        return Profile(**rows[0])

    async def get_profile(self, user_id: str) -> Profile | None:
        rows = await self._request("GET", f"/profiles?user_id=eq.{user_id}&select=*")
        return Profile(**rows[0]) if rows else None

    async def get_or_create_conversation(self, user_id: str) -> tuple[str, str]:
        rows = await self._request("GET", f"/tutor_conversations?user_id=eq.{user_id}&select=id,title&order=updated_at.desc&limit=1")
        if rows: return rows[0]["id"], rows[0]["title"]
        rows = await self._request("POST", "/tutor_conversations", json={"user_id": user_id, "title": "和我的 Tutor 聊聊"}, headers={"Prefer": "return=representation"})
        return rows[0]["id"], rows[0]["title"]

    async def list_messages(self, user_id: str, conversation_id: str) -> list[Message]:
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned: return []
        rows = await self._request("GET", f"/tutor_messages?conversation_id=eq.{conversation_id}&select=id,role,content,created_at&order=created_at.asc")
        return [Message(**row) for row in rows]

    async def list_recent_messages(self, user_id: str, conversation_id: str, limit: int = 8) -> list[Message]:
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned: return []
        rows = await self._request("GET", f"/tutor_messages?conversation_id=eq.{conversation_id}&select=id,role,content,created_at&order=created_at.desc&limit={limit}")
        return [Message(**row) for row in reversed(rows)]

    async def add_message(self, user_id: str, conversation_id: str, role: str, content: str) -> Message:
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned: raise PermissionError("conversation does not belong to user")
        rows = await self._request("POST", "/tutor_messages", json={"conversation_id": conversation_id, "role": role, "content": content}, headers={"Prefer": "return=representation"})
        await self._request("PATCH", f"/tutor_conversations?id=eq.{conversation_id}", json={"updated_at": now().isoformat()})
        return Message(**rows[0])

    async def create_content_report(self, user_id: str, data: ContentReportInput) -> ContentReport:
        messages = await self._request("GET", f"/tutor_messages?id=eq.{quote(data.message_id, safe='')}&role=eq.assistant&select=id,conversation_id")
        if not messages:
            raise LookupError("可举报的 AI 回答不存在")
        conversation_id = messages[0]["conversation_id"]
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned:
            raise LookupError("可举报的 AI 回答不存在")
        timestamp = now().isoformat()
        rows = await self._request(
            "POST", "/content_reports?on_conflict=user_id,message_id",
            json={
                "user_id": user_id, **data.model_dump(exclude_none=True),
                "status": "pending", "resolution_message": None,
                "reviewed_at": None, "resolved_at": None,
                "created_at": timestamp,
            },
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return ContentReport(**rows[0])

    async def list_content_reports(self, user_id: str, limit: int = 1_000) -> list[ContentReport]:
        rows = await self._request(
            "GET",
            f"/content_reports?user_id=eq.{user_id}&select=*&order=created_at.desc&limit={limit}",
        )
        return [ContentReport(**row) for row in rows]

    async def _content_report_for_operations(self, report: dict[str, Any]) -> OperationsContentReport:
        messages = await self._request(
            "GET",
            f"/tutor_messages?id=eq.{quote(str(report['message_id']), safe='')}&select=content,created_at&limit=1",
        )
        if not messages:
            raise LookupError("举报对应的 AI 回答不存在")
        return OperationsContentReport(
            **report,
            reported_content=messages[0]["content"],
            reported_content_created_at=messages[0]["created_at"],
        )

    async def list_content_reports_for_operations(self, report_status: ContentReportStatus | None = None, limit: int = 100) -> list[OperationsContentReport]:
        status_filter = f"&status=eq.{report_status}" if report_status else ""
        rows = await self._request(
            "GET",
            f"/content_reports?select=*&order=created_at.asc&limit={limit}{status_filter}",
        )
        if not rows:
            return []
        message_ids = ",".join(quote(str(row["message_id"]), safe="") for row in rows)
        messages = await self._request(
            "GET", f"/tutor_messages?id=in.({message_ids})&select=id,content,created_at",
        )
        message_by_id = {str(message["id"]): message for message in messages}
        result = []
        for row in rows:
            message = message_by_id.get(str(row["message_id"]))
            if not message:
                raise LookupError("举报对应的 AI 回答不存在")
            result.append(OperationsContentReport(
                **row,
                reported_content=message["content"],
                reported_content_created_at=message["created_at"],
            ))
        return result

    async def review_content_report(self, report_id: str, data: ContentReportReviewInput) -> OperationsContentReport:
        report_filter = quote(report_id, safe="")
        current = await self._request("GET", f"/content_reports?id=eq.{report_filter}&select=*&limit=1")
        if not current:
            raise LookupError("举报记录不存在")
        if current[0]["status"] == "resolved":
            raise ValueError("已完成的举报不能再次修改；用户重新提交后可重新进入待处理队列")
        timestamp = now().isoformat()
        rows = await self._request(
            "PATCH", f"/content_reports?id=eq.{report_filter}",
            json={
                "status": data.status,
                "resolution_message": data.resolution_message,
                "reviewed_at": timestamp,
                "resolved_at": timestamp if data.status == "resolved" else None,
            },
            headers={"Prefer": "return=representation"},
        )
        return await self._content_report_for_operations(rows[0])

    async def create_exam(self, user_id: str, data: ExamInput) -> ExamRecord:
        payload = data.model_dump(exclude={"subjects"}, mode="json")
        rows = await self._request("POST", "/exam_records", json={"user_id": user_id, **payload}, headers={"Prefer": "return=representation"})
        exam = rows[0]
        score_rows = await self._request("POST", "/subject_scores", json=[{"exam_record_id": exam["id"], **item.model_dump()} for item in data.subjects], headers={"Prefer": "return=representation"})
        return ExamRecord(**exam, subjects=[SubjectScore(**item) for item in score_rows])

    async def list_exams(self, user_id: str, limit: int = 10) -> list[ExamRecord]:
        rows = await self._request("GET", f"/exam_records?user_id=eq.{user_id}&select=*,subject_scores(id,subject,score,full_score)&order=exam_date.desc&limit={limit}")
        return [ExamRecord(**{**row, "subjects": row.pop("subject_scores", [])}) for row in rows]

    async def upsert_goal(self, user_id: str, data: GoalInput) -> LearningGoal:
        payload = data.model_dump(exclude={"subject_targets"}, exclude_none=True, mode="json")
        rows = await self._request("POST", "/learning_goals?on_conflict=user_id", json={"user_id": user_id, "goal_type": "admission_target", "status": "in_progress", **payload}, headers={"Prefer": "resolution=merge-duplicates,return=representation"})
        goal = rows[0]
        await self._request("DELETE", f"/subject_targets?goal_id=eq.{goal['id']}")
        targets = await self._request("POST", "/subject_targets", json=[{"goal_id": goal["id"], **item.model_dump()} for item in data.subject_targets], headers={"Prefer": "return=representation"})
        return LearningGoal(**goal, subject_targets=[SubjectTarget(**item) for item in targets])

    async def get_goal(self, user_id: str) -> LearningGoal | None:
        rows = await self._request("GET", f"/learning_goals?user_id=eq.{user_id}&status=eq.in_progress&select=*,subject_targets(id,subject,target_score,full_score)&order=updated_at.desc&limit=1")
        if not rows: return None
        row = rows[0]
        return LearningGoal(**{**row, "subject_targets": row.pop("subject_targets", [])})

    async def replace_plan(self, user_id: str, start, end, tasks: list[dict]) -> list[StudyTask]:
        await self._request("DELETE", f"/study_tasks?user_id=eq.{user_id}&scheduled_date=gte.{start.isoformat()}&scheduled_date=lte.{end.isoformat()}&status=neq.completed")
        current = await self.list_tasks(user_id, start, end)
        existing = {(task.scheduled_date, task.subject) for task in current}
        payload = [{"user_id": user_id, **{**item, "scheduled_date": item["scheduled_date"].isoformat()}, "status": "pending"} for item in tasks if (item["scheduled_date"], item["subject"]) not in existing]
        if payload:
            await self._request("POST", "/study_tasks", json=payload, headers={"Prefer": "return=minimal"})
        return await self.list_tasks(user_id, start, end)

    async def list_tasks(self, user_id: str, start, end) -> list[StudyTask]:
        rows = await self._request("GET", f"/study_tasks?user_id=eq.{user_id}&scheduled_date=gte.{start.isoformat()}&scheduled_date=lte.{end.isoformat()}&select=*&order=scheduled_date.asc,subject.asc")
        return [StudyTask(**row) for row in rows]

    async def update_task(self, user_id: str, task_id: str, data: TaskUpdate) -> StudyTask:
        payload = data.model_dump(exclude_unset=True, exclude_none=True, mode="json")
        if not payload:
            raise ValueError("at least one task field must be provided")
        if "status" in payload:
            payload["completed_at"] = now().isoformat() if payload["status"] == "completed" else None
        rows = await self._request("PATCH", f"/study_tasks?id=eq.{task_id}&user_id=eq.{user_id}", json=payload, headers={"Prefer": "return=representation"})
        if not rows: raise LookupError("学习任务不存在")
        return StudyTask(**rows[0])

    async def save_review(self, user_id: str, week_start, dashboard: LearningDashboard, summary: str) -> WeeklyReview:
        payload = {"user_id": user_id, "week_start": week_start.isoformat(), "task_completion_rate": dashboard.task_completion_rate, "study_minutes": dashboard.total_study_minutes, "score_closeness": dashboard.score_closeness, "continuity": dashboard.continuity, "goal_achievement_index": dashboard.goal_achievement_index, "summary": summary}
        rows = await self._request("POST", "/weekly_reviews?on_conflict=user_id,week_start", json=payload, headers={"Prefer": "resolution=merge-duplicates,return=representation"})
        return WeeklyReview(**rows[0])

    async def list_reviews(self, user_id: str, limit: int = 12) -> list[WeeklyReview]:
        rows = await self._request(
            "GET",
            f"/weekly_reviews?user_id=eq.{user_id}&select=*&order=week_start.desc&limit={limit}",
        )
        return [WeeklyReview(**row) for row in rows]

    async def get_memory_enabled(self, user_id: str) -> bool:
        rows = await self._request("GET", f"/memory_settings?user_id=eq.{user_id}&select=enabled&limit=1")
        return bool(rows[0]["enabled"]) if rows else True

    async def set_memory_enabled(self, user_id: str, enabled: bool) -> bool:
        await self._request(
            "POST", "/memory_settings?on_conflict=user_id",
            json={"user_id": user_id, "enabled": enabled, "updated_at": now().isoformat()},
            headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        return enabled

    async def list_memories(self, user_id: str, limit: int = 50) -> list[StudentMemory]:
        rows = await self._request(
            "GET", f"/student_memories?user_id=eq.{user_id}&is_active=eq.true&select=*"
            f"&order=importance.desc,updated_at.desc&limit={limit}",
        )
        timestamp = now()
        return [
            StudentMemory(**row) for row in rows
            if not row.get("expires_at") or datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00")) > timestamp
        ]

    async def upsert_memory(self, user_id: str, data: MemoryCandidate, conversation_id: str | None, source_message_id: str | None) -> StudentMemory:
        fingerprint = memory_fingerprint(data)
        existing = await self._request(
            "GET", f"/student_memories?user_id=eq.{user_id}&fingerprint=eq.{fingerprint}&select=*&limit=1",
        )
        if existing and not existing[0].get("is_active", True):
            return StudentMemory(**existing[0])
        payload = {
            "user_id": user_id,
            **data.model_dump(),
            "source_conversation_id": conversation_id,
            "source_message_id": source_message_id,
            "fingerprint": fingerprint,
            "is_active": True,
            "updated_at": now().isoformat(),
        }
        rows = await self._request(
            "POST", "/student_memories?on_conflict=user_id,fingerprint", json=payload,
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return StudentMemory(**rows[0])

    async def delete_memory(self, user_id: str, memory_id: str) -> bool:
        rows = await self._request(
            "PATCH", f"/student_memories?id=eq.{memory_id}&user_id=eq.{user_id}",
            json={
                "content": "已删除", "subject": None, "importance": 1, "confidence": 0,
                "source_conversation_id": None, "source_message_id": None,
                "is_active": False, "updated_at": now().isoformat(),
            },
            headers={"Prefer": "return=representation"},
        )
        return bool(rows)

    async def clear_memories(self, user_id: str) -> None:
        await self._request(
            "PATCH", f"/student_memories?user_id=eq.{user_id}",
            json={
                "content": "已删除", "subject": None, "importance": 1, "confidence": 0,
                "source_conversation_id": None, "source_message_id": None,
                "is_active": False, "updated_at": now().isoformat(),
            },
        )
        await self._request("DELETE", f"/conversation_summaries?user_id=eq.{user_id}")
        conversations = await self._request("GET", f"/tutor_conversations?user_id=eq.{user_id}&select=id")
        for conversation in conversations:
            messages = await self._request("GET", f"/tutor_messages?conversation_id=eq.{conversation['id']}&select=id")
            await self._request(
                "POST", "/conversation_summaries",
                json={
                    "conversation_id": conversation["id"], "user_id": user_id, "summary": "",
                    "processed_message_count": len(messages), "updated_at": now().isoformat(),
                },
                headers={"Prefer": "return=minimal"},
            )

    async def get_conversation_summary(self, user_id: str, conversation_id: str) -> ConversationSummary | None:
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned: return None
        rows = await self._request(
            "GET", f"/conversation_summaries?conversation_id=eq.{conversation_id}&user_id=eq.{user_id}&select=*",
        )
        return ConversationSummary(**rows[0]) if rows else None

    async def save_conversation_summary(self, user_id: str, conversation_id: str, summary: str, processed_message_count: int) -> ConversationSummary:
        owned = await self._request("GET", f"/tutor_conversations?id=eq.{conversation_id}&user_id=eq.{user_id}&select=id")
        if not owned:
            raise PermissionError("conversation does not belong to user")
        rows = await self._request(
            "POST", "/conversation_summaries?on_conflict=conversation_id",
            json={
                "conversation_id": conversation_id, "user_id": user_id, "summary": summary,
                "processed_message_count": processed_message_count, "updated_at": now().isoformat(),
            },
            headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )
        return ConversationSummary(**rows[0])
