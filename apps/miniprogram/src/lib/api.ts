import Taro from '@tarojs/taro';
import type {
  AccountOverview, AuthSession, LearningDashboard, TutorConversation, TutorMessage,
  StudentProfile,
} from '@haidongqing/contracts';

type Json = Record<string, unknown>;

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) { super(message); }
}

async function request<T>(path: string, token = '', method: 'GET' | 'POST' | 'PUT' = 'GET', data?: unknown): Promise<T> {
  try {
    const response = await Taro.request<T | { detail?: unknown }>({
      url: `${API_BASE_URL.replace(/\/$/, '')}${path}`,
      method,
      data,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
    if (response.statusCode < 200 || response.statusCode >= 300) {
      const body = response.data as { detail?: unknown };
      throw new ApiError(typeof body?.detail === 'string' ? body.detail : '服务暂时不可用', response.statusCode);
    }
    return response.data as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('无法连接海冬青服务，请检查网络和合法域名配置');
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
    },
  };
};

const mapDashboard = (value: Json): LearningDashboard => ({
  goal: null,
  recentExams: [],
  gaps: ((value.gaps as Json[]) || []).map((item) => ({
    subject: String(item.subject),
    currentRate: item.current_rate == null ? undefined : Number(item.current_rate),
    targetRate: Number(item.target_rate),
    gap: item.gap == null ? undefined : Number(item.gap),
    priority: item.priority as LearningDashboard['gaps'][number]['priority'],
    recentRates: (item.recent_rates as number[]) || [],
  })),
  todayTasks: ((value.today_tasks as Json[]) || []).map((item) => ({
    id: String(item.id), title: String(item.title), subject: item.subject as string | undefined,
    content: item.content as string | undefined, scheduledDate: String(item.scheduled_date),
    estimatedMinutes: Number(item.estimated_minutes), status: item.status as LearningDashboard['todayTasks'][number]['status'],
  })),
  weeklyTasks: [],
  taskCompletionRate: Number(value.task_completion_rate),
  scoreCloseness: Number(value.score_closeness),
  continuity: Number(value.continuity),
  goalAchievementIndex: Number(value.goal_achievement_index),
  totalStudyMinutes: Number(value.total_study_minutes),
});

const mapMessage = (value: Json): TutorMessage => ({
  id: String(value.id), role: value.role as TutorMessage['role'], content: String(value.content),
  createdAt: String(value.created_at),
});

const mapProfile = (value: Json): StudentProfile => ({
  nickname: String(value.nickname),
  grade: value.grade as StudentProfile['grade'],
  province: value.province as string | undefined,
  subjectCombination: value.subject_combination as string | undefined,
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

export const api = {
  wechatLogin: async (code: string): Promise<AuthSession> => {
    const value = await request<Json>('/api/v1/auth/wechat', '', 'POST', { code });
    return mapAuthSession(value);
  },
  claimAccountLinkCode: async (token: string, code: string) => mapAuthSession(
    await request<Json>('/api/v1/account/link-code/claim', token, 'POST', { code }),
  ),
  getAccount: async (token: string) => mapAccount(await request<Json>('/api/v1/account', token)),
  getProfile: async (token: string) => mapProfile(await request<Json>('/api/v1/profile', token)),
  saveProfile: async (token: string, profile: StudentProfile) => mapProfile(await request<Json>('/api/v1/profile', token, 'PUT', {
    nickname: profile.nickname, grade: profile.grade, province: profile.province,
    subject_combination: profile.subjectCombination, daily_study_minutes: profile.dailyStudyMinutes,
    target_university: profile.targetUniversity, target_major: profile.targetMajor,
    weakest_subject: profile.weakestSubject,
  })),
  getDashboard: async (token: string) => mapDashboard(await request<Json>('/api/v1/learning/dashboard', token)),
  getConversation: async (token: string): Promise<TutorConversation> => {
    const value = await request<Json>('/api/v1/tutor/conversation', token);
    return { id: String(value.id), title: String(value.title), messages: ((value.messages as Json[]) || []).map(mapMessage) };
  },
  chat: async (token: string, message: string, conversationId?: string) => {
    const value = await request<Json>('/api/v1/tutor/chat', token, 'POST', { message, conversation_id: conversationId });
    return { conversationId: String(value.conversation_id), message: mapMessage(value.message as Json) };
  },
};
