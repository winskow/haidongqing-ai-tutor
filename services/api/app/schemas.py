from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


IdentityProvider = Literal["demo", "supabase", "wechat_miniprogram"]
MembershipTier = Literal["free", "plus", "pro"]


class AccountIdentity(BaseModel):
    provider: IdentityProvider
    email: str | None = None


class MembershipEntitlement(BaseModel):
    tier: MembershipTier
    status: Literal["active", "paused", "expired"]
    ai_daily_message_limit: int = Field(ge=0)
    ai_messages_used_today: int = Field(ge=0)
    ai_messages_remaining_today: int = Field(ge=0)
    ai_input_tokens_today: int = Field(ge=0)
    ai_output_tokens_today: int = Field(ge=0)


class AccountOverview(BaseModel):
    user_id: str
    identities: list[AccountIdentity]
    entitlement: MembershipEntitlement


class WechatLoginInput(BaseModel):
    code: str = Field(min_length=1, max_length=256)


class AuthUser(BaseModel):
    id: str
    email: str = ""


class AuthSession(BaseModel):
    access_token: str
    expires_in: int = Field(gt=0)
    user: AuthUser
    account: AccountOverview


class AccountLinkCode(BaseModel):
    code: str
    expires_at: datetime


class AccountLinkClaimInput(BaseModel):
    code: str = Field(min_length=8, max_length=20)


class AccountDeletionInput(BaseModel):
    confirmation: Literal["DELETE"]


LegalDocumentKey = Literal["terms", "privacy", "minor_protection", "ai_notice"]
AgeGroup = Literal["adult", "minor_14_plus", "minor_under_14"]


class LegalDocumentSection(BaseModel):
    heading: str
    body: str


class LegalDocument(BaseModel):
    key: LegalDocumentKey
    title: str
    version: str
    effective_date: date
    sections: list[LegalDocumentSection]


class LegalPolicyBundle(BaseModel):
    operator_name: str
    contact_email: str
    production_ready: bool
    ai_enabled: bool
    ai_provider_name: str
    ai_service_filing_number: str | None = None
    documents: list[LegalDocument]


class LegalConsentInput(BaseModel):
    policy_version: str = Field(min_length=1, max_length=50)
    age_group: AgeGroup
    guardian_confirmed: bool = False
    ai_data_consent: bool = False
    accepted_documents: list[LegalDocumentKey] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_consent(self):
        required = {"terms", "privacy", "minor_protection", "ai_notice"}
        if set(self.accepted_documents) != required:
            raise ValueError("all required legal documents must be accepted")
        if len(self.accepted_documents) != len(set(self.accepted_documents)):
            raise ValueError("accepted documents must be unique")
        if self.age_group == "minor_under_14" and not self.guardian_confirmed:
            raise ValueError("guardian confirmation is required for users under 14")
        if self.age_group == "minor_under_14" and self.ai_data_consent:
            raise ValueError("AI Tutor is not available to users under 14 in the initial release")
        return self


class LegalConsentStatus(BaseModel):
    accepted: bool
    policy_version: str | None = None
    age_group: AgeGroup | None = None
    guardian_confirmed: bool = False
    ai_data_consent: bool = False
    ai_data_consent_at: datetime | None = None
    accepted_documents: list[LegalDocumentKey] = Field(default_factory=list)
    accepted_at: datetime | None = None
    current_policy_version: str
    requires_renewal: bool


class TutorAvailability(BaseModel):
    enabled: bool
    available: bool
    provider_name: str
    consent_required: bool
    can_request_consent: bool
    reason: str | None = None


class ProfileInput(BaseModel):
    nickname: str = Field(min_length=1, max_length=50)
    grade: Literal["高一", "高二", "高三"] | None = None
    province: str | None = Field(default=None, max_length=50)
    subject_combination: str | None = Field(default=None, max_length=100)
    current_total_score: float | None = Field(default=None, ge=0, le=1000)
    rank: int | None = Field(default=None, ge=1)
    total_students: int | None = Field(default=None, ge=1)
    target_university: str | None = Field(default=None, max_length=100)
    target_major: str | None = Field(default=None, max_length=100)
    daily_study_minutes: int | None = Field(default=None, ge=0, le=1440)
    weakest_subject: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def validate_rank(self):
        if self.rank and self.total_students and self.rank > self.total_students:
            raise ValueError("rank cannot exceed total_students")
        return self


class Profile(ProfileInput):
    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message cannot be empty")
        return value


class Message(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    ai_generated: bool = False

    @model_validator(mode="after")
    def label_ai_content(self):
        self.ai_generated = self.role == "assistant"
        return self


class ChatResponse(BaseModel):
    conversation_id: str
    message: Message


ContentReportReason = Literal["inaccurate", "harmful", "privacy", "other"]
ContentReportStatus = Literal["pending", "reviewed", "resolved"]


class ContentReportInput(BaseModel):
    message_id: str = Field(min_length=1, max_length=100)
    reason: ContentReportReason
    detail: str | None = Field(default=None, max_length=1000)


class ContentReport(BaseModel):
    id: str
    user_id: str
    message_id: str
    reason: ContentReportReason
    detail: str | None = None
    status: ContentReportStatus = "pending"
    resolution_message: str | None = None
    reviewed_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class ContentReportReviewInput(BaseModel):
    status: Literal["reviewed", "resolved"]
    resolution_message: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_resolution_message(self):
        if self.status == "resolved" and not (self.resolution_message or "").strip():
            raise ValueError("resolution message is required when resolving a report")
        if self.resolution_message is not None:
            self.resolution_message = self.resolution_message.strip() or None
        return self


class OperationsContentReport(ContentReport):
    reported_content: str
    reported_content_created_at: datetime


class OperationsRuntimeMetrics(BaseModel):
    app_version: str
    environment: str
    process_started_at: datetime
    generated_at: datetime
    uptime_seconds: float = Field(ge=0)
    active_requests: int = Field(ge=0)
    total_requests: int = Field(ge=0)
    responses_2xx: int = Field(ge=0)
    responses_3xx: int = Field(ge=0)
    responses_4xx: int = Field(ge=0)
    responses_5xx: int = Field(ge=0)
    average_duration_ms: float = Field(ge=0)
    max_duration_ms: float = Field(ge=0)


class Conversation(BaseModel):
    id: str
    title: str
    messages: list[Message]


MemoryType = Literal[
    "learning_preference",
    "learning_difficulty",
    "study_habit",
    "motivation",
    "commitment",
    "other",
]


class MemoryCandidate(BaseModel):
    memory_type: MemoryType
    subject: str | None = Field(default=None, max_length=30)
    content: str = Field(min_length=2, max_length=300)
    importance: int = Field(default=3, ge=1, le=5)
    confidence: float = Field(default=0.8, ge=0, le=1)


class StudentMemory(MemoryCandidate):
    id: str
    user_id: str
    source_conversation_id: str | None = None
    source_message_id: str | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None


class ConversationSummary(BaseModel):
    conversation_id: str
    summary: str
    processed_message_count: int = Field(ge=0)
    updated_at: datetime


class MemorySettingsUpdate(BaseModel):
    enabled: bool


class MemoryOverview(BaseModel):
    enabled: bool
    conversation_summary: str | None = None
    memories: list[StudentMemory]


class SubjectScoreInput(BaseModel):
    subject: str = Field(min_length=1, max_length=30)
    score: float = Field(ge=0, le=300)
    full_score: float = Field(gt=0, le=300)

    @model_validator(mode="after")
    def score_within_full_score(self):
        if self.score > self.full_score:
            raise ValueError("score cannot exceed full_score")
        return self


class ExamInput(BaseModel):
    exam_name: str = Field(min_length=1, max_length=100)
    exam_date: date
    total_score: float = Field(ge=0, le=1500)
    rank: int | None = Field(default=None, ge=1)
    total_students: int | None = Field(default=None, ge=1)
    subjects: list[SubjectScoreInput] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_exam(self):
        if self.rank and self.total_students and self.rank > self.total_students:
            raise ValueError("rank cannot exceed total_students")
        names = [item.subject for item in self.subjects]
        if len(names) != len(set(names)):
            raise ValueError("subjects must be unique")
        return self


class SubjectScore(SubjectScoreInput):
    id: str


class ExamRecord(BaseModel):
    id: str
    user_id: str
    exam_name: str
    exam_date: date
    total_score: float
    rank: int | None = None
    total_students: int | None = None
    subjects: list[SubjectScore]
    created_at: datetime


class SubjectTargetInput(BaseModel):
    subject: str = Field(min_length=1, max_length=30)
    target_score: float = Field(gt=0, le=300)
    full_score: float = Field(gt=0, le=300)

    @model_validator(mode="after")
    def target_within_full_score(self):
        if self.target_score > self.full_score:
            raise ValueError("target_score cannot exceed full_score")
        return self


class GoalInput(BaseModel):
    title: str = Field(default="我的升学目标", min_length=1, max_length=100)
    target_university: str | None = Field(default=None, max_length=100)
    target_major: str | None = Field(default=None, max_length=100)
    target_total_score: float | None = Field(default=None, ge=0, le=1500)
    target_rank: int | None = Field(default=None, ge=1)
    target_date: date | None = None
    subject_targets: list[SubjectTargetInput] = Field(min_length=1, max_length=12)


class SubjectTarget(SubjectTargetInput):
    id: str


class LearningGoal(BaseModel):
    id: str
    user_id: str
    title: str
    target_university: str | None = None
    target_major: str | None = None
    target_total_score: float | None = None
    target_rank: int | None = None
    target_date: date | None = None
    status: str
    subject_targets: list[SubjectTarget]
    created_at: datetime
    updated_at: datetime


class SubjectGap(BaseModel):
    subject: str
    current_rate: float | None = None
    target_rate: float
    gap: float | None = None
    priority: Literal["高", "中", "低", "待录入"]
    recent_rates: list[float]


class StudyTask(BaseModel):
    id: str
    user_id: str
    title: str
    subject: str | None = None
    knowledge_point: str | None = None
    content: str | None = None
    scheduled_date: date
    estimated_minutes: int
    actual_minutes: int | None = None
    status: Literal["pending", "in_progress", "completed", "cancelled"]
    result_note: str | None = None
    source_reason: str | None = None
    completed_at: datetime | None = None
    created_at: datetime


class TaskUpdate(BaseModel):
    status: Literal["pending", "in_progress", "completed", "cancelled"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    knowledge_point: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=1000)
    scheduled_date: date | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)
    result_note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_change(self):
        if not any(getattr(self, field) is not None for field in self.model_fields_set):
            raise ValueError("at least one task field must be provided")
        return self


class PlanRequest(BaseModel):
    start_date: date | None = None


class WeeklyReview(BaseModel):
    id: str
    user_id: str
    week_start: date
    task_completion_rate: float
    study_minutes: int
    score_closeness: float
    continuity: float
    goal_achievement_index: float
    summary: str
    created_at: datetime


class LearningDashboard(BaseModel):
    goal: LearningGoal | None
    recent_exams: list[ExamRecord]
    gaps: list[SubjectGap]
    today_tasks: list[StudyTask]
    weekly_tasks: list[StudyTask]
    task_completion_rate: float
    score_closeness: float
    continuity: float
    goal_achievement_index: float
    total_study_minutes: int


class AccountDataExport(BaseModel):
    generated_at: datetime
    account: AccountOverview
    legal_consent: LegalConsentStatus
    profile: Profile | None
    exams: list[ExamRecord]
    goal: LearningGoal | None
    tasks: list[StudyTask]
    weekly_reviews: list[WeeklyReview]
    conversation: Conversation
    memory: MemoryOverview
    content_reports: list[ContentReport]


class ProvincePolicy(BaseModel):
    code: str = Field(min_length=2, max_length=10)
    name: str
    admission_year: int = Field(ge=2020, le=2100)
    choice_unit: str
    max_choices: int = Field(gt=0, le=200)
    ranking_basis: str
    selectable_subjects: list[str]
    subject_selection_mode: Literal["three_plus_three", "three_plus_one_plus_two", "arts_science"] = "three_plus_three"
    official_source_url: str
    status: Literal["pilot", "active", "archived"] = "pilot"


class AdmissionProgram(BaseModel):
    id: str
    province_code: str
    admission_year: int
    batch: str
    university_code: str
    university_name: str
    major_code: str
    major_name: str
    choice_group_code: str | None = None
    city: str | None = None
    university_type: str | None = None
    education_level: str
    required_subjects: list[str]
    requirement_mode: Literal["all", "any", "none"]
    plan_count: int | None = None
    tuition: int | None = None
    min_score: float | None = None
    min_rank: int | None = None
    source_label: str
    source_url: str | None = None
    data_status: Literal["demo", "official", "expired"]


class AdmissionDataSource(BaseModel):
    id: str
    province_code: str
    admission_year: int
    batch: str
    title: str
    page_url: str
    download_url: str
    file_sha256: str
    file_size: int = Field(ge=1)
    row_count: int = Field(ge=0)
    retrieved_at: datetime
    data_status: Literal["official", "expired"]


class AdmissionHistoricalResult(BaseModel):
    id: str
    source_document_id: str
    province_code: str
    admission_year: int
    batch: str
    source_row: int = Field(ge=2)
    university_code: str
    university_name: str
    major_code: str
    major_name: str
    plan_count: int | None = Field(default=None, ge=0)
    admitted_count: int | None = Field(default=None, ge=0)
    min_score: float | None = None
    min_score_text: str | None = None
    min_rank: int | None = Field(default=None, gt=0)
    min_rank_text: str | None = None
    tie_breaker: str | None = None
    data_status: Literal["official", "expired"]


class AdmissionHistoryResponse(BaseModel):
    province_code: str
    years: list[int]
    total: int = Field(ge=0)
    notice: str
    sources: list[AdmissionDataSource]
    results: list[AdmissionHistoricalResult]


class AdmissionScoreLineSource(BaseModel):
    id: str
    province_code: str
    admission_year: int
    title: str
    page_url: str
    page_sha256: str = Field(min_length=64, max_length=64)
    page_size: int = Field(ge=1)
    line_count: int = Field(ge=0)
    retrieved_at: datetime
    data_status: Literal["official", "expired"]


class AdmissionScoreLine(BaseModel):
    id: str
    source_id: str
    province_code: str
    admission_year: int
    category: str
    line_type: str
    line_name: str
    score: float = Field(ge=0, le=1500)
    note: str | None = None
    data_status: Literal["official", "expired"]


class AdmissionScoreLinesResponse(BaseModel):
    province_code: str
    years: list[int]
    notice: str
    sources: list[AdmissionScoreLineSource]
    lines: list[AdmissionScoreLine]


class AdmissionRankTableSource(BaseModel):
    id: str
    province_code: str
    admission_year: int
    track: str
    candidate_category: str
    title: str
    page_url: str
    download_url: str
    file_sha256: str = Field(min_length=64, max_length=64)
    file_size: int = Field(ge=1)
    row_count: int = Field(ge=1)
    retrieved_at: datetime
    data_status: Literal["official", "expired"]


class AdmissionRankTableEntry(BaseModel):
    id: str
    source_id: str
    province_code: str
    admission_year: int
    track: str
    candidate_category: str
    source_row: int = Field(ge=1)
    score: int = Field(ge=0, le=1500)
    score_text: str
    count_at_score: int = Field(ge=0)
    cumulative_count: int = Field(ge=0)
    data_status: Literal["official", "expired"]


class AdmissionRankTableResponse(BaseModel):
    province_code: str
    years: list[int]
    notice: str
    sources: list[AdmissionRankTableSource]
    entries: list[AdmissionRankTableEntry]


class AdmissionCoverageDimension(BaseModel):
    key: Literal["score_lines", "admission_history", "rank_table", "admission_plan"]
    label: str
    status: Literal["covered", "partial", "missing"]
    years: list[int] = Field(default_factory=list)
    document_count: int = Field(default=0, ge=0)
    record_count: int | None = Field(default=None, ge=0)
    note: str


class ProvinceAdmissionCoverage(BaseModel):
    province_code: str
    province_name: str
    coverage_level: Literal["uncovered", "reference_only", "history_partial", "history_multi_year", "core_ready"]
    latest_year: int | None = None
    official_recommendation_ready: bool
    dimensions: list[AdmissionCoverageDimension]
    gaps: list[str]
    next_action: str


class AdmissionCoverageReport(BaseModel):
    generated_at: date
    target_dimensions: list[str]
    total_provinces: int = Field(ge=0)
    basic_covered_provinces: int = Field(ge=0)
    history_provinces: int = Field(ge=0)
    score_line_provinces: int = Field(ge=0)
    rank_table_provinces: int = Field(ge=0)
    admission_plan_provinces: int = Field(ge=0)
    official_recommendation_ready_provinces: int = Field(ge=0)
    provinces: list[ProvinceAdmissionCoverage]


class AdmissionRecommendationInput(BaseModel):
    province_code: str = Field(default="ZJ", min_length=2, max_length=10)
    admission_year: int | None = Field(default=None, ge=2020, le=2100)
    rank: int = Field(ge=1, le=10_000_000)
    score: float | None = Field(default=None, ge=0, le=1500)
    selected_subjects: list[str] = Field(min_length=1, max_length=7)
    keyword: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=30, ge=1, le=100)

    @field_validator("selected_subjects")
    @classmethod
    def normalize_subjects(cls, value: list[str]) -> list[str]:
        normalized = [item.strip() for item in value if item.strip()]
        if len(normalized) != len(set(normalized)):
            raise ValueError("selected_subjects must be unique")
        return normalized


class AdmissionRecommendation(BaseModel):
    category: Literal["冲", "稳", "保"]
    rank_gap: int
    rationale: str
    program: AdmissionProgram


class AdmissionRecommendationResponse(BaseModel):
    policy: ProvincePolicy
    student_rank: int
    score: float | None = None
    selected_subjects: list[str]
    data_notice: str
    generated_at: datetime
    recommendations: list[AdmissionRecommendation]


class AdmissionFeature(BaseModel):
    key: str
    title: str
    description: str
    icon: str
    group: Literal["catalog", "planning", "special"]
    status: Literal["active", "official_reference", "planned"]
    category_filter: str | None = None


class AdmissionArticle(BaseModel):
    id: str
    province_code: str | None = None
    category: str
    title: str
    summary: str
    published_at: date | None = None
    source_name: str
    source_url: str
    is_official: bool
    is_pinned: bool
    data_status: Literal["official", "editorial", "expired"]


class AdmissionsHubResponse(BaseModel):
    policy: ProvincePolicy
    features: list[AdmissionFeature]
    categories: list[str]
    articles: list[AdmissionArticle]
