import Taro from '@tarojs/taro';
import { requestRetryDelayMs, shouldRetryRequest } from '@haidongqing/contracts/request-policy';
import { session } from '@/lib/session';
import type {
  AccountOverview, AdmissionArticle, AdmissionCoverageReport, AdmissionFeature, AdmissionHistoricalResult, AdmissionHistoryResponse, AdmissionProgram, AdmissionRecommendationResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse, AgeGroup, AuthSession,
  ContentReport, ContentReportReason, ExamRecord, LearningDashboard, LearningGoal, LegalConsentStatus, LegalDocumentKey, LegalPolicyBundle, MemoryOverview, ProvincePolicy, StudentMemory, StudyTask, StudyTaskUpdate, SubjectScore, SubjectTarget, TutorAvailability, TutorConversation, TutorMessage, StudentProfile, WeeklyReview,
} from '@haidongqing/contracts';

type Json = Record<string, unknown>;
const REQUEST_TIMEOUT_MS = 15_000;
const TUTOR_REQUEST_TIMEOUT_MS = 90_000;
const wait = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));
let handlingUnauthorized = false;

function handleUnauthorized() {
  if (handlingUnauthorized) return;
  handlingUnauthorized = true;
  session.clear();
  void Taro.reLaunch({ url: '/pages/home/index' }).finally(() => { handlingUnauthorized = false; });
}

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) { super(message); }
}

async function request<T>(path: string, token = '', method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = 'GET', data?: unknown, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  for (let attempt = 0; ; attempt += 1) {
    try {
      const response = await Taro.request<T | { detail?: unknown }>({
        url: `${API_BASE_URL.replace(/\/$/, '')}${path}`,
        method,
        data,
        timeout: timeoutMs,
        header: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (response.statusCode < 200 || response.statusCode >= 300) {
        if (shouldRetryRequest({ method, attempt, status: response.statusCode })) {
          await wait(requestRetryDelayMs(attempt));
          continue;
        }
        if (response.statusCode === 401 && token) handleUnauthorized();
        const body = response.data as { detail?: unknown };
        const detail = typeof body?.detail === 'string' ? body.detail : '服务暂时不可用';
        const requestId = response.header['X-Request-ID'] || response.header['x-request-id'];
        throw new ApiError(`${detail}${requestId ? `（请求编号：${requestId}）` : ''}`, response.statusCode);
      }
      return response.data as T;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      if (shouldRetryRequest({ method, attempt, networkError: true })) {
        await wait(requestRetryDelayMs(attempt));
        continue;
      }
      if (error && typeof error === 'object' && 'errMsg' in error && String(error.errMsg).toLowerCase().includes('timeout')) {
        throw new ApiError('请求超时，请检查网络后重试');
      }
      throw new ApiError('无法连接海冬青服务，请检查网络和合法域名配置');
    }
  }
}

const mapAccount = (value: Json): AccountOverview => {
  const entitlement = value.entitlement as Json;
  return {
    userId: String(value.user_id),
    identities: ((value.identities as Json[]) || []).map((item) => ({
      provider: item.provider as AccountOverview['identities'][number]['provider'],
      email: item.email as string | undefined,
    })),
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

const optionalNumber = (value: unknown) => value == null ? undefined : Number(value);
const mapSubjectScore = (value: Json): SubjectScore => ({
  id: value.id as string | undefined, subject: String(value.subject), score: Number(value.score), fullScore: Number(value.full_score),
});
const mapExam = (value: Json): ExamRecord => ({
  id: String(value.id), examName: String(value.exam_name), examDate: String(value.exam_date), totalScore: Number(value.total_score),
  rank: optionalNumber(value.rank), totalStudents: optionalNumber(value.total_students),
  subjects: ((value.subjects as Json[]) || []).map(mapSubjectScore),
});
const mapSubjectTarget = (value: Json): SubjectTarget => ({
  id: value.id as string | undefined, subject: String(value.subject), targetScore: Number(value.target_score), fullScore: Number(value.full_score),
});
const mapGoal = (value: Json): LearningGoal => ({
  id: String(value.id), title: String(value.title), targetUniversity: value.target_university as string | undefined,
  targetMajor: value.target_major as string | undefined, targetTotalScore: optionalNumber(value.target_total_score),
  targetRank: optionalNumber(value.target_rank), targetDate: value.target_date as string | undefined,
  subjectTargets: ((value.subject_targets as Json[]) || []).map(mapSubjectTarget),
});
const mapTask = (value: Json): StudyTask => ({
  id: String(value.id), title: String(value.title), subject: value.subject as string | undefined,
  knowledgePoint: value.knowledge_point as string | undefined, content: value.content as string | undefined,
  scheduledDate: String(value.scheduled_date), estimatedMinutes: Number(value.estimated_minutes),
  actualMinutes: optionalNumber(value.actual_minutes), status: value.status as StudyTask['status'],
  resultNote: value.result_note as string | undefined, sourceReason: value.source_reason as string | undefined,
  completedAt: value.completed_at as string | undefined,
});
const mapMemory = (value: Json): StudentMemory => ({
  id: String(value.id), memoryType: value.memory_type as StudentMemory['memoryType'],
  subject: value.subject as string | undefined, content: String(value.content),
  importance: Number(value.importance), confidence: Number(value.confidence),
  createdAt: String(value.created_at), updatedAt: String(value.updated_at),
});
const mapMemoryOverview = (value: Json): MemoryOverview => ({
  enabled: Boolean(value.enabled), conversationSummary: value.conversation_summary as string | undefined,
  memories: ((value.memories as Json[]) || []).map(mapMemory),
});
const mapWeeklyReview = (value: Json): WeeklyReview => ({
  id: String(value.id), weekStart: String(value.week_start),
  taskCompletionRate: Number(value.task_completion_rate), studyMinutes: Number(value.study_minutes),
  scoreCloseness: Number(value.score_closeness), continuity: Number(value.continuity),
  goalAchievementIndex: Number(value.goal_achievement_index), summary: String(value.summary),
  createdAt: String(value.created_at),
});
const mapDashboard = (value: Json): LearningDashboard => ({
  goal: value.goal ? mapGoal(value.goal as Json) : null,
  recentExams: ((value.recent_exams as Json[]) || []).map(mapExam),
  gaps: ((value.gaps as Json[]) || []).map((item) => ({
    subject: String(item.subject),
    currentRate: item.current_rate == null ? undefined : Number(item.current_rate),
    targetRate: Number(item.target_rate),
    gap: item.gap == null ? undefined : Number(item.gap),
    priority: item.priority as LearningDashboard['gaps'][number]['priority'],
    recentRates: (item.recent_rates as number[]) || [],
  })),
  todayTasks: ((value.today_tasks as Json[]) || []).map(mapTask),
  weeklyTasks: ((value.weekly_tasks as Json[]) || []).map(mapTask),
  taskCompletionRate: Number(value.task_completion_rate),
  scoreCloseness: Number(value.score_closeness),
  continuity: Number(value.continuity),
  goalAchievementIndex: Number(value.goal_achievement_index),
  totalStudyMinutes: Number(value.total_study_minutes),
});

const mapMessage = (value: Json): TutorMessage => ({
  id: String(value.id), role: value.role as TutorMessage['role'], content: String(value.content),
  createdAt: String(value.created_at), aiGenerated: Boolean(value.ai_generated ?? value.role === 'assistant'),
});

const mapContentReport = (value: Json): ContentReport => ({
  id: String(value.id), messageId: String(value.message_id), reason: value.reason as ContentReportReason,
  detail: value.detail as string | undefined, status: value.status as ContentReport['status'],
  resolutionMessage: value.resolution_message as string | undefined,
  reviewedAt: value.reviewed_at as string | undefined, resolvedAt: value.resolved_at as string | undefined,
  createdAt: String(value.created_at),
});

const mapProfile = (value: Json): StudentProfile => ({
  nickname: String(value.nickname),
  grade: value.grade as StudentProfile['grade'],
  province: value.province as string | undefined,
  subjectCombination: value.subject_combination as string | undefined,
  currentTotalScore: value.current_total_score == null ? undefined : Number(value.current_total_score),
  rank: value.rank == null ? undefined : Number(value.rank),
  totalStudents: value.total_students == null ? undefined : Number(value.total_students),
  dailyStudyMinutes: value.daily_study_minutes == null ? undefined : Number(value.daily_study_minutes),
  targetUniversity: value.target_university as string | undefined,
  targetMajor: value.target_major as string | undefined,
  weakestSubject: value.weakest_subject as string | undefined,
});

const mapAuthSession = (value: Json): AuthSession => ({
  accessToken: String(value.access_token), expiresIn: Number(value.expires_in),
  user: { id: String((value.user as Json).id), email: String((value.user as Json).email || '') },
  account: mapAccount(value.account as Json),
});
const mapLegalPolicyBundle = (value: Json): LegalPolicyBundle => ({
  operatorName: String(value.operator_name), contactEmail: String(value.contact_email || ''),
  productionReady: Boolean(value.production_ready),
  aiEnabled: Boolean(value.ai_enabled), aiProviderName: String(value.ai_provider_name),
  aiServiceFilingNumber: value.ai_service_filing_number as string | undefined,
  documents: ((value.documents as Json[]) || []).map((document) => ({
    key: document.key as LegalDocumentKey, title: String(document.title), version: String(document.version),
    effectiveDate: String(document.effective_date),
    sections: ((document.sections as Json[]) || []).map((section) => ({ heading: String(section.heading), body: String(section.body) })),
  })),
});
const mapLegalConsent = (value: Json): LegalConsentStatus => ({
  accepted: Boolean(value.accepted), policyVersion: value.policy_version as string | undefined,
  ageGroup: value.age_group as AgeGroup | undefined, guardianConfirmed: Boolean(value.guardian_confirmed),
  aiDataConsent: Boolean(value.ai_data_consent), aiDataConsentAt: value.ai_data_consent_at as string | undefined,
  acceptedDocuments: (value.accepted_documents as LegalDocumentKey[]) || [], acceptedAt: value.accepted_at as string | undefined,
  currentPolicyVersion: String(value.current_policy_version), requiresRenewal: Boolean(value.requires_renewal),
});
const mapProvincePolicy = (value: Json): ProvincePolicy => ({
  code: String(value.code), name: String(value.name), admissionYear: Number(value.admission_year),
  choiceUnit: String(value.choice_unit), maxChoices: Number(value.max_choices), rankingBasis: String(value.ranking_basis),
  selectableSubjects: (value.selectable_subjects as string[]) || [], officialSourceUrl: String(value.official_source_url),
  subjectSelectionMode: value.subject_selection_mode as ProvincePolicy['subjectSelectionMode'],
  status: value.status as ProvincePolicy['status'],
});
const mapAdmissionProgram = (value: Json): AdmissionProgram => ({
  id: String(value.id), provinceCode: String(value.province_code), admissionYear: Number(value.admission_year), batch: String(value.batch),
  universityCode: String(value.university_code), universityName: String(value.university_name), majorCode: String(value.major_code),
  majorName: String(value.major_name), choiceGroupCode: value.choice_group_code as string | undefined, city: value.city as string | undefined, universityType: value.university_type as string | undefined,
  educationLevel: String(value.education_level), requiredSubjects: (value.required_subjects as string[]) || [],
  requirementMode: value.requirement_mode as AdmissionProgram['requirementMode'], planCount: optionalNumber(value.plan_count),
  tuition: optionalNumber(value.tuition), minScore: optionalNumber(value.min_score), minRank: optionalNumber(value.min_rank),
  sourceLabel: String(value.source_label), sourceUrl: value.source_url as string | undefined,
  dataStatus: value.data_status as AdmissionProgram['dataStatus'],
});
const mapAdmissionResponse = (value: Json): AdmissionRecommendationResponse => ({
  policy: mapProvincePolicy(value.policy as Json), studentRank: Number(value.student_rank), score: optionalNumber(value.score),
  selectedSubjects: (value.selected_subjects as string[]) || [], dataNotice: String(value.data_notice), generatedAt: String(value.generated_at),
  recommendations: ((value.recommendations as Json[]) || []).map((item) => ({
    category: item.category as '冲' | '稳' | '保', rankGap: Number(item.rank_gap), rationale: String(item.rationale),
    program: mapAdmissionProgram(item.program as Json),
  })),
});
const mapAdmissionHistoricalResult = (value: Json): AdmissionHistoricalResult => ({
  id: String(value.id), sourceDocumentId: String(value.source_document_id), provinceCode: String(value.province_code),
  admissionYear: Number(value.admission_year), batch: String(value.batch), sourceRow: Number(value.source_row),
  universityCode: String(value.university_code), universityName: String(value.university_name),
  majorCode: String(value.major_code), majorName: String(value.major_name), planCount: optionalNumber(value.plan_count), admittedCount: optionalNumber(value.admitted_count),
  minScore: optionalNumber(value.min_score), minScoreText: value.min_score_text as string | undefined,
  minRank: optionalNumber(value.min_rank), minRankText: value.min_rank_text as string | undefined,
  tieBreaker: value.tie_breaker as string | undefined, dataStatus: value.data_status as AdmissionHistoricalResult['dataStatus'],
});
const mapAdmissionHistory = (value: Json): AdmissionHistoryResponse => ({
  provinceCode: String(value.province_code), years: (value.years as number[]) || [], total: Number(value.total), notice: String(value.notice),
  sources: ((value.sources as Json[]) || []).map((item) => ({
    id: String(item.id), provinceCode: String(item.province_code), admissionYear: Number(item.admission_year), batch: String(item.batch),
    title: String(item.title), pageUrl: String(item.page_url), downloadUrl: String(item.download_url), fileSha256: String(item.file_sha256),
    fileSize: Number(item.file_size), rowCount: Number(item.row_count), retrievedAt: String(item.retrieved_at), dataStatus: item.data_status as 'official' | 'expired',
  })),
  results: ((value.results as Json[]) || []).map(mapAdmissionHistoricalResult),
});
const mapAdmissionScoreLines = (value: Json): AdmissionScoreLinesResponse => ({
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
const mapAdmissionCoverage = (value: Json): AdmissionCoverageReport => ({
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
const mapAdmissionFeature = (value: Json): AdmissionFeature => ({
  key: String(value.key), title: String(value.title), description: String(value.description), icon: String(value.icon),
  group: value.group as AdmissionFeature['group'], status: value.status as AdmissionFeature['status'],
  categoryFilter: value.category_filter as string | undefined,
});
const mapAdmissionArticle = (value: Json): AdmissionArticle => ({
  id: String(value.id), provinceCode: value.province_code as string | undefined, category: String(value.category),
  title: String(value.title), summary: String(value.summary), publishedAt: value.published_at as string | undefined,
  sourceName: String(value.source_name), sourceUrl: String(value.source_url), isOfficial: Boolean(value.is_official),
  isPinned: Boolean(value.is_pinned), dataStatus: value.data_status as AdmissionArticle['dataStatus'],
});
const mapAdmissionsHub = (value: Json): AdmissionsHubResponse => ({
  policy: mapProvincePolicy(value.policy as Json),
  features: ((value.features as Json[]) || []).map(mapAdmissionFeature),
  categories: (value.categories as string[]) || [],
  articles: ((value.articles as Json[]) || []).map(mapAdmissionArticle),
});

export const api = {
  wechatLogin: async (code: string): Promise<AuthSession> => {
    const value = await request<Json>('/api/v1/auth/wechat', '', 'POST', { code });
    return mapAuthSession(value);
  },
  claimAccountLinkCode: async (token: string, code: string) => mapAuthSession(
    await request<Json>('/api/v1/account/link-code/claim', token, 'POST', { code }),
  ),
  getAccount: async (token: string) => mapAccount(await request<Json>('/api/v1/account', token)),
  exportAccount: async (token: string) => request<Json>('/api/v1/account/export', token),
  deleteAccount: async (token: string) => request<void>('/api/v1/account', token, 'DELETE', { confirmation: 'DELETE' }),
  getLegalPolicies: async () => mapLegalPolicyBundle(await request<Json>('/api/v1/legal/policies')),
  getLegalConsent: async (token: string) => mapLegalConsent(await request<Json>('/api/v1/legal/consent', token)),
  saveLegalConsent: async (token: string, policyVersion: string, ageGroup: AgeGroup, guardianConfirmed: boolean, aiDataConsent: boolean) => mapLegalConsent(
    await request<Json>('/api/v1/legal/consent', token, 'PUT', {
      policy_version: policyVersion,
      age_group: ageGroup,
      guardian_confirmed: guardianConfirmed,
      ai_data_consent: aiDataConsent,
      accepted_documents: ['terms', 'privacy', 'minor_protection', 'ai_notice'],
    }),
  ),
  getAdmissionProvinces: async (token: string) => (await request<Json[]>('/api/v1/admissions/provinces', token)).map(mapProvincePolicy),
  getAdmissionsHub: async (token: string, provinceCode = 'ZJ', category = '全部') => mapAdmissionsHub(
    await request<Json>(`/api/v1/admissions/hub?province_code=${encodeURIComponent(provinceCode)}&category=${encodeURIComponent(category)}`, token),
  ),
  getAdmissionHistory: async (token: string, provinceCode = 'ZJ', keyword = '', targetRank?: number) => mapAdmissionHistory(
    await request<Json>(`/api/v1/admissions/history?province_code=${encodeURIComponent(provinceCode)}&keyword=${encodeURIComponent(keyword)}${targetRank ? `&target_rank=${targetRank}` : ''}&limit=30`, token),
  ),
  getAdmissionScoreLines: async (token: string, provinceCode = 'ZJ') => mapAdmissionScoreLines(
    await request<Json>(`/api/v1/admissions/score-lines?province_code=${encodeURIComponent(provinceCode)}`, token),
  ),
  getAdmissionCoverage: async (token: string) => mapAdmissionCoverage(
    await request<Json>('/api/v1/admissions/coverage', token),
  ),
  recommendAdmissions: async (token: string, input: { provinceCode?: string; rank: number; selectedSubjects: string[]; keyword?: string }) => mapAdmissionResponse(
    await request<Json>('/api/v1/admissions/recommendations', token, 'POST', {
      province_code: input.provinceCode || 'ZJ', rank: input.rank, selected_subjects: input.selectedSubjects, keyword: input.keyword, limit: 30,
    }),
  ),
  getProfile: async (token: string) => mapProfile(await request<Json>('/api/v1/profile', token)),
  saveProfile: async (token: string, profile: StudentProfile) => mapProfile(await request<Json>('/api/v1/profile', token, 'PUT', {
    nickname: profile.nickname, grade: profile.grade, province: profile.province,
    subject_combination: profile.subjectCombination, current_total_score: profile.currentTotalScore,
    rank: profile.rank, total_students: profile.totalStudents, daily_study_minutes: profile.dailyStudyMinutes,
    target_university: profile.targetUniversity, target_major: profile.targetMajor,
    weakest_subject: profile.weakestSubject,
  })),
  createExam: async (token: string, input: { examName: string; examDate: string; totalScore: number; rank?: number; totalStudents?: number; subjects: Omit<SubjectScore, 'id'>[] }): Promise<ExamRecord> => mapExam(
    await request<Json>('/api/v1/exams', token, 'POST', {
      exam_name: input.examName, exam_date: input.examDate, total_score: input.totalScore,
      rank: input.rank, total_students: input.totalStudents,
      subjects: input.subjects.map((subject) => ({ subject: subject.subject, score: subject.score, full_score: subject.fullScore })),
    }),
  ),
  listExams: async (token: string): Promise<ExamRecord[]> => (await request<Json[]>('/api/v1/exams', token)).map(mapExam),
  getGoal: async (token: string): Promise<LearningGoal> => mapGoal(await request<Json>('/api/v1/learning-goal', token)),
  saveGoal: async (token: string, input: { title: string; targetUniversity?: string; targetMajor?: string; targetTotalScore?: number; targetRank?: number; targetDate?: string; subjectTargets: Omit<SubjectTarget, 'id'>[] }): Promise<LearningGoal> => mapGoal(
    await request<Json>('/api/v1/learning-goal', token, 'PUT', {
      title: input.title, target_university: input.targetUniversity, target_major: input.targetMajor,
      target_total_score: input.targetTotalScore, target_rank: input.targetRank, target_date: input.targetDate,
      subject_targets: input.subjectTargets.map((target) => ({ subject: target.subject, target_score: target.targetScore, full_score: target.fullScore })),
    }),
  ),
  generatePlan: async (token: string): Promise<StudyTask[]> => (
    await request<Json[]>('/api/v1/learning/plan', token, 'POST', {})
  ).map(mapTask),
  updateTask: async (token: string, taskId: string, input: StudyTaskUpdate): Promise<StudyTask> => mapTask(
    await request<Json>(`/api/v1/study-tasks/${encodeURIComponent(taskId)}`, token, 'PATCH', {
      status: input.status, title: input.title, knowledge_point: input.knowledgePoint, content: input.content,
      scheduled_date: input.scheduledDate, estimated_minutes: input.estimatedMinutes,
      actual_minutes: input.actualMinutes, result_note: input.resultNote,
    }),
  ),
  getMemory: async (token: string): Promise<MemoryOverview> => mapMemoryOverview(
    await request<Json>('/api/v1/tutor/memory', token),
  ),
  setMemoryEnabled: async (token: string, enabled: boolean): Promise<MemoryOverview> => mapMemoryOverview(
    await request<Json>('/api/v1/tutor/memory/settings', token, 'PUT', { enabled }),
  ),
  deleteMemory: async (token: string, memoryId: string): Promise<void> => request<void>(
    `/api/v1/tutor/memory/${encodeURIComponent(memoryId)}`, token, 'DELETE',
  ),
  clearMemory: async (token: string): Promise<void> => request<void>('/api/v1/tutor/memory', token, 'DELETE'),
  createReview: async (token: string): Promise<WeeklyReview> => mapWeeklyReview(
    await request<Json>('/api/v1/learning/review', token, 'POST', {}),
  ),
  listReviews: async (token: string): Promise<WeeklyReview[]> => (
    await request<Json[]>('/api/v1/learning/reviews', token)
  ).map(mapWeeklyReview),
  getDashboard: async (token: string) => mapDashboard(await request<Json>('/api/v1/learning/dashboard', token)),
  getConversation: async (token: string): Promise<TutorConversation> => {
    const value = await request<Json>('/api/v1/tutor/conversation', token);
    return { id: String(value.id), title: String(value.title), messages: ((value.messages as Json[]) || []).map(mapMessage) };
  },
  chat: async (token: string, message: string, conversationId?: string) => {
    const value = await request<Json>('/api/v1/tutor/chat', token, 'POST', { message, conversation_id: conversationId }, TUTOR_REQUEST_TIMEOUT_MS);
    return { conversationId: String(value.conversation_id), message: mapMessage(value.message as Json) };
  },
  reportTutorMessage: async (token: string, messageId: string, reason: ContentReportReason): Promise<ContentReport> => mapContentReport(
    await request<Json>('/api/v1/tutor/reports', token, 'POST', { message_id: messageId, reason }),
  ),
  listTutorReports: async (token: string): Promise<ContentReport[]> => (
    await request<Json[]>('/api/v1/tutor/reports', token)
  ).map(mapContentReport),
  getTutorStatus: async (token: string): Promise<TutorAvailability> => {
    const value = await request<Json>('/api/v1/tutor/status', token);
    return {
      enabled: Boolean(value.enabled), available: Boolean(value.available), providerName: String(value.provider_name),
      consentRequired: Boolean(value.consent_required), canRequestConsent: Boolean(value.can_request_consent),
      reason: value.reason as string | undefined,
    };
  },
};
