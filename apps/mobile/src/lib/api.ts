import type { AccountDataExport, AccountLinkCode, AccountOverview, AdmissionArticle, AdmissionCoverageReport, AdmissionFeature, AdmissionHistoricalResult, AdmissionHistoryResponse, AdmissionProgram, AdmissionRecommendationResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse, AgeGroup, ContentReport, ContentReportReason, ExamRecord, LearningDashboard, LearningGoal, LegalConsentStatus, LegalDocumentKey, LegalPolicyBundle, MemoryOverview, ProvincePolicy, StudentMemory, StudentProfile, StudyTask, StudyTaskUpdate, SubjectScore, SubjectTarget, TaskStatus, TutorAvailability, TutorConversation, TutorMessage, WeeklyReview } from '@/types';
import { requestRetryDelayMs, shouldRetryRequest } from '@haidongqing/contracts/request-policy';

const configuredBaseUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
const baseUrl = (configuredBaseUrl || (__DEV__ ? 'http://127.0.0.1:8000' : '')).replace(/\/$/, '');
const REQUEST_TIMEOUT_MS = 15_000;
const TUTOR_REQUEST_TIMEOUT_MS = 90_000;
const wait = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) { super(message); }
}

type UnauthorizedHandler = () => void | Promise<void>;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  unauthorizedHandler = handler;
}

async function request<T>(path: string, token: string, init?: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  if (!baseUrl) throw new ApiError('生产 API 地址尚未配置，请联系管理员。');
  if (!__DEV__ && !baseUrl.startsWith('https://')) throw new ApiError('生产环境必须使用 HTTPS API。');
  const method = String(init?.method || 'GET').toUpperCase();
  for (let attempt = 0; ; attempt += 1) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), timeoutMs);
    let response: Response;
    try {
      response = await fetch(`${baseUrl}${path}`, {
        ...init,
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...init?.headers,
        },
      });
    } catch (reason) {
      if (shouldRetryRequest({ method, attempt, networkError: true })) {
        await wait(requestRetryDelayMs(attempt));
        continue;
      }
      if (reason instanceof Error && reason.name === 'AbortError') throw new ApiError('请求超时，请检查网络后重试。');
      throw new ApiError('无法连接海冬青服务，请检查网络后重试。');
    } finally {
      clearTimeout(timeout);
    }
    if (!response.ok) {
      if (shouldRetryRequest({ method, attempt, status: response.status })) {
        await wait(requestRetryDelayMs(attempt));
        continue;
      }
      if (response.status === 401 && token && unauthorizedHandler) {
        await unauthorizedHandler();
      }
      const body = await response.json().catch(() => ({})) as { detail?: unknown };
      const detail = typeof body.detail === 'string'
        ? body.detail
        : Array.isArray(body.detail)
          ? body.detail.map((item) => typeof item === 'object' && item && 'msg' in item ? String(item.msg) : String(item)).join('；')
          : '服务暂时不可用，请稍后重试。';
      const requestId = response.headers.get('x-request-id');
      throw new ApiError(`${detail}${requestId ? `（请求编号：${requestId}）` : ''}`, response.status);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }
}

function toApiProfile(profile: StudentProfile) {
  return {
    nickname: profile.nickname,
    grade: profile.grade,
    province: profile.province,
    subject_combination: profile.subjectCombination,
    current_total_score: profile.currentTotalScore,
    rank: profile.rank,
    total_students: profile.totalStudents,
    target_university: profile.targetUniversity,
    target_major: profile.targetMajor,
    daily_study_minutes: profile.dailyStudyMinutes,
    weakest_subject: profile.weakestSubject,
  };
}

function fromApiProfile(value: Record<string, unknown>): StudentProfile {
  return {
    nickname: String(value.nickname),
    grade: value.grade as StudentProfile['grade'],
    province: value.province as string | undefined,
    subjectCombination: value.subject_combination as string | undefined,
    currentTotalScore: value.current_total_score as number | undefined,
    rank: value.rank as number | undefined,
    totalStudents: value.total_students as number | undefined,
    targetUniversity: value.target_university as string | undefined,
    targetMajor: value.target_major as string | undefined,
    dailyStudyMinutes: value.daily_study_minutes as number | undefined,
    weakestSubject: value.weakest_subject as string | undefined,
  };
}

function toMessage(value: { id: string; role: 'user' | 'assistant'; content: string; created_at: string; ai_generated?: boolean }): TutorMessage {
  return { id: value.id, role: value.role, content: value.content, createdAt: value.created_at, aiGenerated: Boolean(value.ai_generated ?? value.role === 'assistant') };
}

type Json = Record<string, unknown>;
const optionalNumber = (value: unknown) => value == null ? undefined : Number(value);
const toSubjectScore = (value: Json): SubjectScore => ({ id: value.id as string | undefined, subject: String(value.subject), score: Number(value.score), fullScore: Number(value.full_score) });
const toExam = (value: Json): ExamRecord => ({ id: String(value.id), examName: String(value.exam_name), examDate: String(value.exam_date), totalScore: Number(value.total_score), rank: optionalNumber(value.rank), totalStudents: optionalNumber(value.total_students), subjects: (value.subjects as Json[] || []).map(toSubjectScore) });
const toSubjectTarget = (value: Json): SubjectTarget => ({ id: value.id as string | undefined, subject: String(value.subject), targetScore: Number(value.target_score), fullScore: Number(value.full_score) });
const toGoal = (value: Json): LearningGoal => ({ id: String(value.id), title: String(value.title), targetUniversity: value.target_university as string | undefined, targetMajor: value.target_major as string | undefined, targetTotalScore: optionalNumber(value.target_total_score), targetRank: optionalNumber(value.target_rank), targetDate: value.target_date as string | undefined, subjectTargets: (value.subject_targets as Json[] || []).map(toSubjectTarget) });
const toTask = (value: Json): StudyTask => ({ id: String(value.id), title: String(value.title), subject: value.subject as string | undefined, knowledgePoint: value.knowledge_point as string | undefined, content: value.content as string | undefined, scheduledDate: String(value.scheduled_date), estimatedMinutes: Number(value.estimated_minutes), actualMinutes: optionalNumber(value.actual_minutes), status: value.status as TaskStatus, resultNote: value.result_note as string | undefined, sourceReason: value.source_reason as string | undefined, completedAt: value.completed_at as string | undefined });
const toDashboard = (value: Json): LearningDashboard => ({ goal: value.goal ? toGoal(value.goal as Json) : null, recentExams: (value.recent_exams as Json[] || []).map(toExam), gaps: (value.gaps as Json[] || []).map((item) => ({ subject: String(item.subject), currentRate: optionalNumber(item.current_rate), targetRate: Number(item.target_rate), gap: optionalNumber(item.gap), priority: item.priority as LearningDashboard['gaps'][number]['priority'], recentRates: (item.recent_rates as number[]) || [] })), todayTasks: (value.today_tasks as Json[] || []).map(toTask), weeklyTasks: (value.weekly_tasks as Json[] || []).map(toTask), taskCompletionRate: Number(value.task_completion_rate), scoreCloseness: Number(value.score_closeness), continuity: Number(value.continuity), goalAchievementIndex: Number(value.goal_achievement_index), totalStudyMinutes: Number(value.total_study_minutes) });
const toWeeklyReview = (value: Json): WeeklyReview => ({ id: String(value.id), weekStart: String(value.week_start), taskCompletionRate: Number(value.task_completion_rate), studyMinutes: Number(value.study_minutes), scoreCloseness: Number(value.score_closeness), continuity: Number(value.continuity), goalAchievementIndex: Number(value.goal_achievement_index), summary: String(value.summary), createdAt: String(value.created_at) });
const toMemory = (value: Json): StudentMemory => ({ id: String(value.id), memoryType: value.memory_type as StudentMemory['memoryType'], subject: value.subject as string | undefined, content: String(value.content), importance: Number(value.importance), confidence: Number(value.confidence), createdAt: String(value.created_at), updatedAt: String(value.updated_at) });
const toMemoryOverview = (value: Json): MemoryOverview => ({ enabled: Boolean(value.enabled), conversationSummary: value.conversation_summary as string | undefined, memories: (value.memories as Json[] || []).map(toMemory) });
const toContentReport = (value: Json): ContentReport => ({
  id: String(value.id), messageId: String(value.message_id), reason: value.reason as ContentReportReason,
  detail: value.detail as string | undefined, status: value.status as ContentReport['status'],
  resolutionMessage: value.resolution_message as string | undefined,
  reviewedAt: value.reviewed_at as string | undefined, resolvedAt: value.resolved_at as string | undefined,
  createdAt: String(value.created_at),
});
const toAccount = (value: Json): AccountOverview => {
  const entitlement = value.entitlement as Json;
  return {
    userId: String(value.user_id),
    identities: (value.identities as Json[] || []).map((item) => ({ provider: item.provider as AccountOverview['identities'][number]['provider'], email: item.email as string | undefined })),
    entitlement: {
      tier: entitlement.tier as AccountOverview['entitlement']['tier'],
      status: entitlement.status as AccountOverview['entitlement']['status'],
      aiDailyMessageLimit: Number(entitlement.ai_daily_message_limit),
      aiMessagesUsedToday: Number(entitlement.ai_messages_used_today),
      aiMessagesRemainingToday: Number(entitlement.ai_messages_remaining_today),
      aiInputTokensToday: Number(entitlement.ai_input_tokens_today || 0),
      aiOutputTokensToday: Number(entitlement.ai_output_tokens_today || 0),
    },
  };
};
const toLegalPolicyBundle = (value: Json): LegalPolicyBundle => ({
  operatorName: String(value.operator_name),
  contactEmail: String(value.contact_email || ''),
  productionReady: Boolean(value.production_ready),
  aiEnabled: Boolean(value.ai_enabled),
  aiProviderName: String(value.ai_provider_name),
  aiServiceFilingNumber: value.ai_service_filing_number as string | undefined,
  documents: ((value.documents as Json[]) || []).map((document) => ({
    key: document.key as LegalDocumentKey,
    title: String(document.title),
    version: String(document.version),
    effectiveDate: String(document.effective_date),
    sections: ((document.sections as Json[]) || []).map((section) => ({
      heading: String(section.heading), body: String(section.body),
    })),
  })),
});
const toLegalConsent = (value: Json): LegalConsentStatus => ({
  accepted: Boolean(value.accepted),
  policyVersion: value.policy_version as string | undefined,
  ageGroup: value.age_group as AgeGroup | undefined,
  guardianConfirmed: Boolean(value.guardian_confirmed),
  aiDataConsent: Boolean(value.ai_data_consent),
  aiDataConsentAt: value.ai_data_consent_at as string | undefined,
  acceptedDocuments: (value.accepted_documents as LegalDocumentKey[]) || [],
  acceptedAt: value.accepted_at as string | undefined,
  currentPolicyVersion: String(value.current_policy_version),
  requiresRenewal: Boolean(value.requires_renewal),
});
const toAccountExport = (value: Json): AccountDataExport => {
  const conversation = value.conversation as Json;
  return {
    generatedAt: String(value.generated_at),
    account: toAccount(value.account as Json),
    legalConsent: toLegalConsent(value.legal_consent as Json),
    profile: value.profile ? fromApiProfile(value.profile as Json) : undefined,
    exams: (value.exams as Json[] || []).map(toExam),
    goal: value.goal ? toGoal(value.goal as Json) : undefined,
    tasks: (value.tasks as Json[] || []).map(toTask),
    weeklyReviews: (value.weekly_reviews as Json[] || []).map(toWeeklyReview),
    conversation: {
      id: String(conversation.id), title: String(conversation.title),
      messages: (conversation.messages as Json[] || []).map((message) => toMessage(message as { id: string; role: 'user' | 'assistant'; content: string; created_at: string; ai_generated?: boolean })),
    },
    memory: toMemoryOverview(value.memory as Json),
    contentReports: (value.content_reports as Json[] || []).map(toContentReport),
  };
};
const toProvincePolicy = (value: Json): ProvincePolicy => ({
  code: String(value.code), name: String(value.name), admissionYear: Number(value.admission_year),
  choiceUnit: String(value.choice_unit), maxChoices: Number(value.max_choices),
  rankingBasis: String(value.ranking_basis), selectableSubjects: (value.selectable_subjects as string[]) || [],
  subjectSelectionMode: value.subject_selection_mode as ProvincePolicy['subjectSelectionMode'],
  officialSourceUrl: String(value.official_source_url), status: value.status as ProvincePolicy['status'],
});
const toAdmissionProgram = (value: Json): AdmissionProgram => ({
  id: String(value.id), provinceCode: String(value.province_code), admissionYear: Number(value.admission_year),
  batch: String(value.batch), universityCode: String(value.university_code), universityName: String(value.university_name),
  majorCode: String(value.major_code), majorName: String(value.major_name), choiceGroupCode: value.choice_group_code as string | undefined, city: value.city as string | undefined,
  universityType: value.university_type as string | undefined, educationLevel: String(value.education_level),
  requiredSubjects: (value.required_subjects as string[]) || [], requirementMode: value.requirement_mode as AdmissionProgram['requirementMode'],
  planCount: optionalNumber(value.plan_count), tuition: optionalNumber(value.tuition), minScore: optionalNumber(value.min_score),
  minRank: optionalNumber(value.min_rank), sourceLabel: String(value.source_label), sourceUrl: value.source_url as string | undefined,
  dataStatus: value.data_status as AdmissionProgram['dataStatus'],
});
const toAdmissionResponse = (value: Json): AdmissionRecommendationResponse => ({
  policy: toProvincePolicy(value.policy as Json), studentRank: Number(value.student_rank),
  score: optionalNumber(value.score), selectedSubjects: (value.selected_subjects as string[]) || [],
  dataNotice: String(value.data_notice), generatedAt: String(value.generated_at),
  recommendations: ((value.recommendations as Json[]) || []).map((item) => ({
    category: item.category as '冲' | '稳' | '保', rankGap: Number(item.rank_gap),
    rationale: String(item.rationale), program: toAdmissionProgram(item.program as Json),
  })),
});
const toAdmissionHistoricalResult = (value: Json): AdmissionHistoricalResult => ({
  id: String(value.id), sourceDocumentId: String(value.source_document_id), provinceCode: String(value.province_code),
  admissionYear: Number(value.admission_year), batch: String(value.batch), sourceRow: Number(value.source_row),
  universityCode: String(value.university_code), universityName: String(value.university_name),
  majorCode: String(value.major_code), majorName: String(value.major_name), planCount: optionalNumber(value.plan_count), admittedCount: optionalNumber(value.admitted_count),
  minScore: optionalNumber(value.min_score), minScoreText: value.min_score_text as string | undefined,
  minRank: optionalNumber(value.min_rank), minRankText: value.min_rank_text as string | undefined,
  tieBreaker: value.tie_breaker as string | undefined, dataStatus: value.data_status as AdmissionHistoricalResult['dataStatus'],
});
const toAdmissionHistory = (value: Json): AdmissionHistoryResponse => ({
  provinceCode: String(value.province_code), years: (value.years as number[]) || [], total: Number(value.total), notice: String(value.notice),
  sources: ((value.sources as Json[]) || []).map((item) => ({
    id: String(item.id), provinceCode: String(item.province_code), admissionYear: Number(item.admission_year), batch: String(item.batch),
    title: String(item.title), pageUrl: String(item.page_url), downloadUrl: String(item.download_url), fileSha256: String(item.file_sha256),
    fileSize: Number(item.file_size), rowCount: Number(item.row_count), retrievedAt: String(item.retrieved_at), dataStatus: item.data_status as 'official' | 'expired',
  })),
  results: ((value.results as Json[]) || []).map(toAdmissionHistoricalResult),
});
const toAdmissionScoreLines = (value: Json): AdmissionScoreLinesResponse => ({
  provinceCode: String(value.province_code), years: (value.years as number[]) || [], notice: String(value.notice),
  sources: ((value.sources as Json[]) || []).map((item) => ({
    id: String(item.id), provinceCode: String(item.province_code), admissionYear: Number(item.admission_year),
    title: String(item.title), pageUrl: String(item.page_url), pageSha256: String(item.page_sha256),
    pageSize: Number(item.page_size), lineCount: Number(item.line_count), retrievedAt: String(item.retrieved_at),
    dataStatus: item.data_status as 'official' | 'expired',
  })),
  lines: ((value.lines as Json[]) || []).map((item) => ({
    id: String(item.id), sourceId: String(item.source_id), provinceCode: String(item.province_code),
    admissionYear: Number(item.admission_year), category: String(item.category), lineType: String(item.line_type),
    lineName: String(item.line_name), score: Number(item.score), note: item.note as string | undefined,
    dataStatus: item.data_status as 'official' | 'expired',
  })),
});
const toAdmissionCoverage = (value: Json): AdmissionCoverageReport => ({
  generatedAt: String(value.generated_at), targetDimensions: (value.target_dimensions as string[]) || [],
  totalProvinces: Number(value.total_provinces), basicCoveredProvinces: Number(value.basic_covered_provinces),
  historyProvinces: Number(value.history_provinces), scoreLineProvinces: Number(value.score_line_provinces),
  rankTableProvinces: Number(value.rank_table_provinces), admissionPlanProvinces: Number(value.admission_plan_provinces),
  officialRecommendationReadyProvinces: Number(value.official_recommendation_ready_provinces),
  provinces: ((value.provinces as Json[]) || []).map((province) => ({
    provinceCode: String(province.province_code), provinceName: String(province.province_name),
    coverageLevel: province.coverage_level as AdmissionCoverageReport['provinces'][number]['coverageLevel'],
    latestYear: province.latest_year == null ? undefined : Number(province.latest_year),
    officialRecommendationReady: Boolean(province.official_recommendation_ready),
    gaps: (province.gaps as string[]) || [], nextAction: String(province.next_action),
    dimensions: ((province.dimensions as Json[]) || []).map((dimension) => ({
      key: dimension.key as AdmissionCoverageReport['provinces'][number]['dimensions'][number]['key'],
      label: String(dimension.label),
      status: dimension.status as AdmissionCoverageReport['provinces'][number]['dimensions'][number]['status'],
      years: (dimension.years as number[]) || [], documentCount: Number(dimension.document_count),
      recordCount: dimension.record_count == null ? undefined : Number(dimension.record_count),
      note: String(dimension.note),
    })),
  })),
});
const toAdmissionFeature = (value: Json): AdmissionFeature => ({
  key: String(value.key), title: String(value.title), description: String(value.description), icon: String(value.icon),
  group: value.group as AdmissionFeature['group'], status: value.status as AdmissionFeature['status'],
  categoryFilter: value.category_filter as string | undefined,
});
const toAdmissionArticle = (value: Json): AdmissionArticle => ({
  id: String(value.id), provinceCode: value.province_code as string | undefined, category: String(value.category),
  title: String(value.title), summary: String(value.summary), publishedAt: value.published_at as string | undefined,
  sourceName: String(value.source_name), sourceUrl: String(value.source_url), isOfficial: Boolean(value.is_official),
  isPinned: Boolean(value.is_pinned), dataStatus: value.data_status as AdmissionArticle['dataStatus'],
});
const toAdmissionsHub = (value: Json): AdmissionsHubResponse => ({
  policy: toProvincePolicy(value.policy as Json),
  features: ((value.features as Json[]) || []).map(toAdmissionFeature),
  categories: (value.categories as string[]) || [],
  articles: ((value.articles as Json[]) || []).map(toAdmissionArticle),
});

export const api = {
  health: () => request<Record<string, unknown>>('/health', ''),
  getLegalPolicies: async () => toLegalPolicyBundle(await request<Json>('/api/v1/legal/policies', '')),
  getLegalConsent: async (token: string) => toLegalConsent(await request<Json>('/api/v1/legal/consent', token)),
  saveLegalConsent: async (token: string, policyVersion: string, ageGroup: AgeGroup, guardianConfirmed: boolean, aiDataConsent: boolean) => toLegalConsent(
    await request<Json>('/api/v1/legal/consent', token, {
      method: 'PUT',
      body: JSON.stringify({
        policy_version: policyVersion,
        age_group: ageGroup,
        guardian_confirmed: guardianConfirmed,
        ai_data_consent: aiDataConsent,
        accepted_documents: ['terms', 'privacy', 'minor_protection', 'ai_notice'],
      }),
    }),
  ),
  getAccount: async (token: string) => toAccount(await request<Json>('/api/v1/account', token)),
  exportAccount: async (token: string) => toAccountExport(await request<Json>('/api/v1/account/export', token)),
  deleteAccount: async (token: string) => request<void>('/api/v1/account', token, {
    method: 'DELETE', body: JSON.stringify({ confirmation: 'DELETE' }),
  }),
  createAccountLinkCode: async (token: string): Promise<AccountLinkCode> => {
    const value = await request<Json>('/api/v1/account/link-code', token, { method: 'POST' });
    return { code: String(value.code), expiresAt: String(value.expires_at) };
  },
  getAdmissionProvinces: async (token: string) => (await request<Json[]>('/api/v1/admissions/provinces', token)).map(toProvincePolicy),
  getAdmissionsHub: async (token: string, provinceCode = 'ZJ', category = '全部') => {
    const query = new URLSearchParams({ province_code: provinceCode, category });
    return toAdmissionsHub(await request<Json>(`/api/v1/admissions/hub?${query}`, token));
  },
  listAdmissionPrograms: async (token: string, provinceCode = 'ZJ', keyword = '') => {
    const query = new URLSearchParams({ province_code: provinceCode, ...(keyword ? { keyword } : {}) });
    return (await request<Json[]>(`/api/v1/admissions/programs?${query}`, token)).map(toAdmissionProgram);
  },
  getAdmissionHistory: async (token: string, provinceCode = 'ZJ', keyword = '', targetRank?: number) => {
    const query = new URLSearchParams({ province_code: provinceCode, ...(keyword ? { keyword } : {}), ...(targetRank ? { target_rank: String(targetRank) } : {}), limit: '30' });
    return toAdmissionHistory(await request<Json>(`/api/v1/admissions/history?${query}`, token));
  },
  getAdmissionScoreLines: async (token: string, provinceCode = 'ZJ') => {
    const query = new URLSearchParams({ province_code: provinceCode });
    return toAdmissionScoreLines(await request<Json>(`/api/v1/admissions/score-lines?${query}`, token));
  },
  getAdmissionCoverage: async (token: string) => toAdmissionCoverage(
    await request<Json>('/api/v1/admissions/coverage', token),
  ),
  recommendAdmissions: async (token: string, input: { provinceCode?: string; rank: number; score?: number; selectedSubjects: string[]; keyword?: string; limit?: number }) => toAdmissionResponse(await request<Json>('/api/v1/admissions/recommendations', token, {
    method: 'POST', body: JSON.stringify({ province_code: input.provinceCode || 'ZJ', rank: input.rank, score: input.score, selected_subjects: input.selectedSubjects, keyword: input.keyword, limit: input.limit || 30 }),
  })),
  saveProfile: (token: string, profile: StudentProfile) =>
    request('/api/v1/profile', token, { method: 'PUT', body: JSON.stringify(toApiProfile(profile)) }),
  getProfile: async (token: string) => fromApiProfile(await request<Record<string, unknown>>('/api/v1/profile', token)),
  getConversation: async (token: string): Promise<TutorConversation> => {
    const value = await request<{ id: string; title: string; messages: { id: string; role: 'user' | 'assistant'; content: string; created_at: string }[] }>('/api/v1/tutor/conversation', token);
    return { id: value.id, title: value.title, messages: value.messages.map(toMessage) };
  },
  chat: async (token: string, message: string, conversationId?: string) => {
    const value = await request<{ conversation_id: string; message: { id: string; role: 'assistant'; content: string; created_at: string } }>('/api/v1/tutor/chat', token, {
      method: 'POST', body: JSON.stringify({ message, conversation_id: conversationId }),
    }, TUTOR_REQUEST_TIMEOUT_MS);
    return { conversationId: value.conversation_id, message: toMessage(value.message) };
  },
  reportTutorMessage: async (token: string, messageId: string, reason: ContentReportReason): Promise<ContentReport> => {
    const value = await request<Json>('/api/v1/tutor/reports', token, {
      method: 'POST', body: JSON.stringify({ message_id: messageId, reason }),
    });
    return toContentReport(value);
  },
  listTutorReports: async (token: string): Promise<ContentReport[]> => (
    await request<Json[]>('/api/v1/tutor/reports', token)
  ).map(toContentReport),
  getTutorStatus: async (token: string): Promise<TutorAvailability> => {
    const value = await request<Json>('/api/v1/tutor/status', token);
    return {
      enabled: Boolean(value.enabled), available: Boolean(value.available), providerName: String(value.provider_name),
      consentRequired: Boolean(value.consent_required), canRequestConsent: Boolean(value.can_request_consent),
      reason: value.reason as string | undefined,
    };
  },
  getMemory: async (token: string) => toMemoryOverview(await request<Json>('/api/v1/tutor/memory', token)),
  setMemoryEnabled: async (token: string, enabled: boolean) => toMemoryOverview(await request<Json>('/api/v1/tutor/memory/settings', token, { method: 'PUT', body: JSON.stringify({ enabled }) })),
  deleteMemory: async (token: string, memoryId: string) => request<void>(`/api/v1/tutor/memory/${memoryId}`, token, { method: 'DELETE' }),
  clearMemory: async (token: string) => request<void>('/api/v1/tutor/memory', token, { method: 'DELETE' }),
  createExam: async (token: string, input: { examName: string; examDate: string; totalScore: number; rank?: number; totalStudents?: number; subjects: Omit<SubjectScore, 'id'>[] }) => toExam(await request<Json>('/api/v1/exams', token, { method: 'POST', body: JSON.stringify({ exam_name: input.examName, exam_date: input.examDate, total_score: input.totalScore, rank: input.rank, total_students: input.totalStudents, subjects: input.subjects.map((item) => ({ subject: item.subject, score: item.score, full_score: item.fullScore })) }) })),
  listExams: async (token: string) => (await request<Json[]>('/api/v1/exams', token)).map(toExam),
  saveGoal: async (token: string, input: { title: string; targetUniversity?: string; targetMajor?: string; targetTotalScore?: number; targetRank?: number; targetDate?: string; subjectTargets: Omit<SubjectTarget, 'id'>[] }) => toGoal(await request<Json>('/api/v1/learning-goal', token, { method: 'PUT', body: JSON.stringify({ title: input.title, target_university: input.targetUniversity, target_major: input.targetMajor, target_total_score: input.targetTotalScore, target_rank: input.targetRank, target_date: input.targetDate, subject_targets: input.subjectTargets.map((item) => ({ subject: item.subject, target_score: item.targetScore, full_score: item.fullScore })) }) })),
  getDashboard: async (token: string) => toDashboard(await request<Json>('/api/v1/learning/dashboard', token)),
  generatePlan: async (token: string) => (await request<Json[]>('/api/v1/learning/plan', token, { method: 'POST', body: '{}' })).map(toTask),
  updateTask: async (token: string, taskId: string, input: StudyTaskUpdate) => toTask(await request<Json>(`/api/v1/study-tasks/${taskId}`, token, {
    method: 'PATCH',
    body: JSON.stringify({
      status: input.status,
      title: input.title,
      knowledge_point: input.knowledgePoint,
      content: input.content,
      scheduled_date: input.scheduledDate,
      estimated_minutes: input.estimatedMinutes,
      actual_minutes: input.actualMinutes,
      result_note: input.resultNote,
    }),
  })),
  createReview: async (token: string): Promise<WeeklyReview> => toWeeklyReview(await request<Json>('/api/v1/learning/review', token, { method: 'POST' })),
  listReviews: async (token: string): Promise<WeeklyReview[]> => (await request<Json[]>('/api/v1/learning/reviews', token)).map(toWeeklyReview),
};
