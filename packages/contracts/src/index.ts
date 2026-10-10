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
  aiInputTokensToday: number;
  aiOutputTokensToday: number;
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

export type LegalDocumentKey = 'terms' | 'privacy' | 'minor_protection' | 'ai_notice';
export type AgeGroup = 'adult' | 'minor_14_plus' | 'minor_under_14';

export interface LegalDocumentSection {
  heading: string;
  body: string;
}

export interface LegalDocument {
  key: LegalDocumentKey;
  title: string;
  version: string;
  effectiveDate: string;
  sections: LegalDocumentSection[];
}

export interface LegalPolicyBundle {
  operatorName: string;
  contactEmail: string;
  productionReady: boolean;
  aiEnabled: boolean;
  aiProviderName: string;
  aiServiceFilingNumber?: string;
  documents: LegalDocument[];
}

export interface LegalConsentStatus {
  accepted: boolean;
  policyVersion?: string;
  ageGroup?: AgeGroup;
  guardianConfirmed: boolean;
  aiDataConsent: boolean;
  aiDataConsentAt?: string;
  acceptedDocuments: LegalDocumentKey[];
  acceptedAt?: string;
  currentPolicyVersion: string;
  requiresRenewal: boolean;
}

export interface TutorAvailability {
  enabled: boolean;
  available: boolean;
  providerName: string;
  consentRequired: boolean;
  canRequestConsent: boolean;
  reason?: string;
}

export interface ProvincePolicy {
  code: string;
  name: string;
  admissionYear: number;
  choiceUnit: string;
  maxChoices: number;
  rankingBasis: string;
  selectableSubjects: string[];
  subjectSelectionMode: 'three_plus_three' | 'three_plus_one_plus_two' | 'arts_science';
  officialSourceUrl: string;
  status: 'pilot' | 'active' | 'archived';
}

export interface AdmissionFeature {
  key: string;
  title: string;
  description: string;
  icon: string;
  group: 'catalog' | 'planning' | 'special';
  status: 'active' | 'official_reference' | 'planned';
  categoryFilter?: string;
}

export interface AdmissionArticle {
  id: string;
  provinceCode?: string;
  category: string;
  title: string;
  summary: string;
  publishedAt?: string;
  sourceName: string;
  sourceUrl: string;
  isOfficial: boolean;
  isPinned: boolean;
  dataStatus: 'official' | 'editorial' | 'expired';
}

export interface AdmissionsHubResponse {
  policy: ProvincePolicy;
  features: AdmissionFeature[];
  categories: string[];
  articles: AdmissionArticle[];
}

export interface AdmissionProgram {
  id: string;
  provinceCode: string;
  admissionYear: number;
  batch: string;
  universityCode: string;
  universityName: string;
  majorCode: string;
  majorName: string;
  choiceGroupCode?: string;
  city?: string;
  universityType?: string;
  educationLevel: string;
  requiredSubjects: string[];
  requirementMode: 'all' | 'any' | 'none';
  planCount?: number;
  tuition?: number;
  minScore?: number;
  minRank?: number;
  sourceLabel: string;
  sourceUrl?: string;
  dataStatus: 'demo' | 'official' | 'expired';
}

export interface AdmissionRecommendation {
  category: '冲' | '稳' | '保';
  rankGap: number;
  rationale: string;
  program: AdmissionProgram;
}

export interface AdmissionRecommendationResponse {
  policy: ProvincePolicy;
  studentRank: number;
  score?: number;
  selectedSubjects: string[];
  dataNotice: string;
  generatedAt: string;
  recommendations: AdmissionRecommendation[];
}

export interface AdmissionDataSource {
  id: string;
  provinceCode: string;
  admissionYear: number;
  batch: string;
  title: string;
  pageUrl: string;
  downloadUrl: string;
  fileSha256: string;
  fileSize: number;
  rowCount: number;
  retrievedAt: string;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionHistoricalResult {
  id: string;
  sourceDocumentId: string;
  provinceCode: string;
  admissionYear: number;
  batch: string;
  sourceRow: number;
  universityCode: string;
  universityName: string;
  majorCode: string;
  majorName: string;
  planCount?: number;
  admittedCount?: number;
  minScore?: number;
  minScoreText?: string;
  minRank?: number;
  minRankText?: string;
  tieBreaker?: string;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionHistoryResponse {
  provinceCode: string;
  years: number[];
  total: number;
  notice: string;
  sources: AdmissionDataSource[];
  results: AdmissionHistoricalResult[];
}

export interface AdmissionScoreLineSource {
  id: string;
  provinceCode: string;
  admissionYear: number;
  title: string;
  pageUrl: string;
  pageSha256: string;
  pageSize: number;
  lineCount: number;
  retrievedAt: string;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionScoreLine {
  id: string;
  sourceId: string;
  provinceCode: string;
  admissionYear: number;
  category: string;
  lineType: 'ordinary_first_section' | 'ordinary_second_section' | 'special_type_control' | string;
  lineName: string;
  score: number;
  note?: string;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionScoreLinesResponse {
  provinceCode: string;
  years: number[];
  notice: string;
  sources: AdmissionScoreLineSource[];
  lines: AdmissionScoreLine[];
}

export interface AdmissionRankTableSource {
  id: string;
  provinceCode: string;
  admissionYear: number;
  track: string;
  candidateCategory: string;
  title: string;
  pageUrl: string;
  downloadUrl: string;
  fileSha256: string;
  fileSize: number;
  rowCount: number;
  retrievedAt: string;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionRankTableEntry {
  id: string;
  sourceId: string;
  provinceCode: string;
  admissionYear: number;
  track: string;
  candidateCategory: string;
  sourceRow: number;
  score: number;
  scoreText: string;
  countAtScore: number;
  cumulativeCount: number;
  dataStatus: 'official' | 'expired';
}

export interface AdmissionRankTableResponse {
  provinceCode: string;
  years: number[];
  notice: string;
  sources: AdmissionRankTableSource[];
  entries: AdmissionRankTableEntry[];
}

export interface AdmissionCoverageDimension {
  key: 'score_lines' | 'admission_history' | 'rank_table' | 'admission_plan';
  label: string;
  status: 'covered' | 'partial' | 'missing';
  years: number[];
  documentCount: number;
  recordCount?: number;
  note: string;
}

export interface ProvinceAdmissionCoverage {
  provinceCode: string;
  provinceName: string;
  coverageLevel: 'uncovered' | 'reference_only' | 'history_partial' | 'history_multi_year' | 'core_ready';
  latestYear?: number;
  officialRecommendationReady: boolean;
  dimensions: AdmissionCoverageDimension[];
  gaps: string[];
  nextAction: string;
}

export interface AdmissionCoverageReport {
  generatedAt: string;
  targetDimensions: string[];
  totalProvinces: number;
  basicCoveredProvinces: number;
  historyProvinces: number;
  scoreLineProvinces: number;
  rankTableProvinces: number;
  admissionPlanProvinces: number;
  officialRecommendationReadyProvinces: number;
  provinces: ProvinceAdmissionCoverage[];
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
  aiGenerated: boolean;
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
  knowledgePoint?: string;
  content?: string;
  scheduledDate: string;
  estimatedMinutes: number;
  actualMinutes?: number;
  status: TaskStatus;
  resultNote?: string;
  sourceReason?: string;
  completedAt?: string;
}

export type ContentReportReason = 'inaccurate' | 'harmful' | 'privacy' | 'other';

export interface ContentReport {
  id: string;
  messageId: string;
  reason: ContentReportReason;
  detail?: string;
  status: 'pending' | 'reviewed' | 'resolved';
  resolutionMessage?: string;
  reviewedAt?: string;
  resolvedAt?: string;
  createdAt: string;
}

export interface StudyTaskUpdate {
  status?: TaskStatus;
  title?: string;
  knowledgePoint?: string;
  content?: string;
  scheduledDate?: string;
  estimatedMinutes?: number;
  actualMinutes?: number;
  resultNote?: string;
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
  createdAt: string;
}

export interface AccountDataExport {
  generatedAt: string;
  account: AccountOverview;
  legalConsent: LegalConsentStatus;
  profile?: StudentProfile;
  exams: ExamRecord[];
  goal?: LearningGoal;
  tasks: StudyTask[];
  weeklyReviews: WeeklyReview[];
  conversation: TutorConversation;
  memory: MemoryOverview;
  contentReports: ContentReport[];
}
