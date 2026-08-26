export const API_V1 = '/api/v1' as const;

export type ClientPlatform = 'mobile' | 'wechat_miniprogram';
export type IdentityProvider = 'demo' | 'supabase' | 'wechat_miniprogram';
export type MembershipTier = 'free' | 'plus' | 'pro';
export type Grade = '高一' | '高二' | '高三';

export interface AuthUser {
  id: string;
  email: string;
}

export interface AccountIdentity {
  provider: IdentityProvider;
  email?: string;
}

export interface MembershipEntitlement {
  tier: MembershipTier;
  status: 'active' | 'paused' | 'expired';
  aiDailyMessageLimit: number;
  aiMessagesUsedToday: number;
  aiMessagesRemainingToday: number;
}

export interface AccountOverview {
  userId: string;
  identities: AccountIdentity[];
  entitlement: MembershipEntitlement;
}

export interface AuthSession {
  accessToken: string;
  expiresIn: number;
  user: AuthUser;
  account: AccountOverview;
}

export interface AccountLinkCode {
  code: string;
  expiresAt: string;
}

export interface StudentProfile {
  nickname: string;
  grade?: Grade;
  province?: string;
  subjectCombination?: string;
  currentTotalScore?: number;
  rank?: number;
  totalStudents?: number;
  targetUniversity?: string;
  targetMajor?: string;
  dailyStudyMinutes?: number;
  weakestSubject?: string;
}

export interface TutorMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
}

export interface TutorConversation {
  id: string;
  title: string;
  messages: TutorMessage[];
}

export type MemoryType = 'learning_preference' | 'learning_difficulty' | 'study_habit' | 'motivation' | 'commitment' | 'other';

export interface StudentMemory {
  id: string;
  memoryType: MemoryType;
  subject?: string;
  content: string;
  importance: number;
  confidence: number;
  createdAt: string;
  updatedAt: string;
}

export interface MemoryOverview {
  enabled: boolean;
  conversationSummary?: string;
  memories: StudentMemory[];
}

export interface SubjectScore {
  id?: string;
  subject: string;
  score: number;
  fullScore: number;
}

export interface ExamRecord {
  id: string;
  examName: string;
  examDate: string;
  totalScore: number;
  rank?: number;
  totalStudents?: number;
  subjects: SubjectScore[];
}

export interface SubjectTarget {
  id?: string;
  subject: string;
  targetScore: number;
  fullScore: number;
}

export interface LearningGoal {
  id: string;
  title: string;
  targetUniversity?: string;
  targetMajor?: string;
  targetTotalScore?: number;
  targetRank?: number;
  targetDate?: string;
  subjectTargets: SubjectTarget[];
}

export interface SubjectGap {
  subject: string;
  currentRate?: number;
  targetRate: number;
  gap?: number;
  priority: '高' | '中' | '低' | '待录入';
  recentRates: number[];
}

export type TaskStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled';

export interface StudyTask {
  id: string;
  title: string;
  subject?: string;
  content?: string;
  scheduledDate: string;
  estimatedMinutes: number;
  actualMinutes?: number;
  status: TaskStatus;
  resultNote?: string;
  sourceReason?: string;
  completedAt?: string;
}

export interface LearningDashboard {
  goal: LearningGoal | null;
  recentExams: ExamRecord[];
  gaps: SubjectGap[];
  todayTasks: StudyTask[];
  weeklyTasks: StudyTask[];
  taskCompletionRate: number;
  scoreCloseness: number;
  continuity: number;
  goalAchievementIndex: number;
  totalStudyMinutes: number;
}

export interface WeeklyReview {
  id: string;
  weekStart: string;
  taskCompletionRate: number;
  studyMinutes: number;
  scoreCloseness: number;
  continuity: number;
  goalAchievementIndex: number;
  summary: string;
}
