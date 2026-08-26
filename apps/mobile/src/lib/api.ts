import type { AccountLinkCode, AccountOverview, ExamRecord, LearningDashboard, LearningGoal, MemoryOverview, StudentMemory, StudentProfile, StudyTask, SubjectScore, SubjectTarget, TaskStatus, TutorConversation, TutorMessage, WeeklyReview } from '@/types';

const baseUrl = (process.env.EXPO_PUBLIC_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) { super(message); }
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError('无法连接 AI 服务，请确认 FastAPI 已启动。');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: unknown };
    const message = typeof body.detail === 'string'
      ? body.detail
      : Array.isArray(body.detail)
        ? body.detail.map((item) => typeof item === 'object' && item && 'msg' in item ? String(item.msg) : String(item)).join('；')
        : '服务暂时不可用，请稍后重试。';
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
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

function toMessage(value: { id: string; role: 'user' | 'assistant'; content: string; created_at: string }): TutorMessage {
  return { id: value.id, role: value.role, content: value.content, createdAt: value.created_at };
}

type Json = Record<string, unknown>;
const optionalNumber = (value: unknown) => value == null ? undefined : Number(value);
const toSubjectScore = (value: Json): SubjectScore => ({ id: value.id as string | undefined, subject: String(value.subject), score: Number(value.score), fullScore: Number(value.full_score) });
const toExam = (value: Json): ExamRecord => ({ id: String(value.id), examName: String(value.exam_name), examDate: String(value.exam_date), totalScore: Number(value.total_score), rank: optionalNumber(value.rank), totalStudents: optionalNumber(value.total_students), subjects: (value.subjects as Json[] || []).map(toSubjectScore) });
const toSubjectTarget = (value: Json): SubjectTarget => ({ id: value.id as string | undefined, subject: String(value.subject), targetScore: Number(value.target_score), fullScore: Number(value.full_score) });
const toGoal = (value: Json): LearningGoal => ({ id: String(value.id), title: String(value.title), targetUniversity: value.target_university as string | undefined, targetMajor: value.target_major as string | undefined, targetTotalScore: optionalNumber(value.target_total_score), targetRank: optionalNumber(value.target_rank), targetDate: value.target_date as string | undefined, subjectTargets: (value.subject_targets as Json[] || []).map(toSubjectTarget) });
const toTask = (value: Json): StudyTask => ({ id: String(value.id), title: String(value.title), subject: value.subject as string | undefined, content: value.content as string | undefined, scheduledDate: String(value.scheduled_date), estimatedMinutes: Number(value.estimated_minutes), actualMinutes: optionalNumber(value.actual_minutes), status: value.status as TaskStatus, resultNote: value.result_note as string | undefined, sourceReason: value.source_reason as string | undefined, completedAt: value.completed_at as string | undefined });
const toDashboard = (value: Json): LearningDashboard => ({ goal: value.goal ? toGoal(value.goal as Json) : null, recentExams: (value.recent_exams as Json[] || []).map(toExam), gaps: (value.gaps as Json[] || []).map((item) => ({ subject: String(item.subject), currentRate: optionalNumber(item.current_rate), targetRate: Number(item.target_rate), gap: optionalNumber(item.gap), priority: item.priority as LearningDashboard['gaps'][number]['priority'], recentRates: (item.recent_rates as number[]) || [] })), todayTasks: (value.today_tasks as Json[] || []).map(toTask), weeklyTasks: (value.weekly_tasks as Json[] || []).map(toTask), taskCompletionRate: Number(value.task_completion_rate), scoreCloseness: Number(value.score_closeness), continuity: Number(value.continuity), goalAchievementIndex: Number(value.goal_achievement_index), totalStudyMinutes: Number(value.total_study_minutes) });
const toMemory = (value: Json): StudentMemory => ({ id: String(value.id), memoryType: value.memory_type as StudentMemory['memoryType'], subject: value.subject as string | undefined, content: String(value.content), importance: Number(value.importance), confidence: Number(value.confidence), createdAt: String(value.created_at), updatedAt: String(value.updated_at) });
const toMemoryOverview = (value: Json): MemoryOverview => ({ enabled: Boolean(value.enabled), conversationSummary: value.conversation_summary as string | undefined, memories: (value.memories as Json[] || []).map(toMemory) });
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
    },
  };
};

export const api = {
  health: () => fetch(`${baseUrl}/health`).then((response) => response.json()),
  getAccount: async (token: string) => toAccount(await request<Json>('/api/v1/account', token)),
  createAccountLinkCode: async (token: string): Promise<AccountLinkCode> => {
    const value = await request<Json>('/api/v1/account/link-code', token, { method: 'POST' });
    return { code: String(value.code), expiresAt: String(value.expires_at) };
  },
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
    });
    return { conversationId: value.conversation_id, message: toMessage(value.message) };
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
  updateTask: async (token: string, taskId: string, status: TaskStatus, actualMinutes?: number, resultNote?: string) => toTask(await request<Json>(`/api/v1/study-tasks/${taskId}`, token, { method: 'PATCH', body: JSON.stringify({ status, actual_minutes: actualMinutes, result_note: resultNote }) })),
  createReview: async (token: string): Promise<WeeklyReview> => {
    const value = await request<Json>('/api/v1/learning/review', token, { method: 'POST' });
    return { id: String(value.id), weekStart: String(value.week_start), taskCompletionRate: Number(value.task_completion_rate), studyMinutes: Number(value.study_minutes), scoreCloseness: Number(value.score_closeness), continuity: Number(value.continuity), goalAchievementIndex: Number(value.goal_achievement_index), summary: String(value.summary) };
  },
};
