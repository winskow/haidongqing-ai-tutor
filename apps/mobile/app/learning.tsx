import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { LearningDashboard, StudyTask, StudyTaskUpdate, TaskStatus, WeeklyReview } from '@/types';
import { colors, radius } from '@/theme';

const localDateKey = (value: Date) => {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
};

const thisWeekStart = () => {
  const value = new Date();
  value.setHours(0, 0, 0, 0);
  value.setDate(value.getDate() - ((value.getDay() + 6) % 7));
  return localDateKey(value);
};

const formatWeek = (value: string) => new Date(`${value}T00:00:00`).toLocaleDateString('zh-CN', {
  month: 'long', day: 'numeric',
});

export default function LearningScreen() {
  const { token } = useAuth();
  const [dashboard, setDashboard] = useState<LearningDashboard>();
  const [reviews, setReviews] = useState<WeeklyReview[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string>();
  const [actionNotice, setActionNotice] = useState('');
  const [actionError, setActionError] = useState('');
  const [selectedTask, setSelectedTask] = useState<StudyTask>();
  const [knowledgePoint, setKnowledgePoint] = useState('');
  const [taskContent, setTaskContent] = useState('');
  const [estimatedMinutes, setEstimatedMinutes] = useState('');
  const [actualMinutes, setActualMinutes] = useState('');
  const [resultNote, setResultNote] = useState('');

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(undefined);
    try {
      const [nextDashboard, nextReviews] = await Promise.all([
        api.getDashboard(token),
        api.listReviews(token),
      ]);
      setDashboard(nextDashboard);
      setReviews(nextReviews);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const generate = async () => {
    if (!token) return;
    setWorking(true);
    try {
      await api.generatePlan(token);
      await load();
    } catch (reason) {
      Alert.alert('暂时不能生成计划', reason instanceof Error ? reason.message : '请稍后重试');
    } finally {
      setWorking(false);
    }
  };

  const openTask = (task: StudyTask) => {
    setSelectedTask(task);
    setKnowledgePoint(task.knowledgePoint || task.title.replace(`${task.subject || ''} · `, ''));
    setTaskContent(task.content || '');
    setEstimatedMinutes(task.estimatedMinutes.toString());
    setActualMinutes((task.actualMinutes ?? task.estimatedMinutes).toString());
    setResultNote(task.resultNote || '');
  };

  const saveTask = async (status?: TaskStatus) => {
    if (!token || !selectedTask) return;
    const point = knowledgePoint.trim();
    const content = taskContent.trim();
    const estimate = Number(estimatedMinutes);
    const actual = Number(actualMinutes);
    if (!point) return Alert.alert('请填写本次要练习的知识点');
    if (!content) return Alert.alert('请填写具体任务步骤');
    if (!Number.isInteger(estimate) || estimate < 1 || estimate > 1440) return Alert.alert('计划用时需为 1–1440 分钟的整数');
    const nextStatus = status || selectedTask.status;
    if (nextStatus === 'completed' && (!Number.isInteger(actual) || actual < 0 || actual > 1440)) return Alert.alert('实际用时需为 0–1440 分钟的整数');
    const update: StudyTaskUpdate = {
      title: [selectedTask.subject, point].filter(Boolean).join(' · ').slice(0, 120),
      knowledgePoint: point,
      content,
      estimatedMinutes: estimate,
      resultNote: resultNote.trim(),
      ...(status ? { status } : {}),
      ...(nextStatus === 'completed' ? { actualMinutes: actual } : {}),
    };
    setWorking(true);
    try {
      await api.updateTask(token, selectedTask.id, update);
      setSelectedTask(undefined);
      await load();
    } catch (reason) {
      Alert.alert('更新失败', reason instanceof Error ? reason.message : '请稍后重试');
    } finally {
      setWorking(false);
    }
  };

  const review = async () => {
    if (!token) return;
    setWorking(true);
    setActionNotice('');
    setActionError('');
    try {
      const value = await api.createReview(token);
      setReviews((current) => [value, ...current.filter((item) => item.weekStart !== value.weekStart)]
        .sort((left, right) => right.weekStart.localeCompare(left.weekStart)));
      setActionNotice('本周复盘已保存，可以随时回来查看。');
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : '复盘生成失败，请稍后重试');
    } finally {
      setWorking(false);
    }
  };

  if (loading) return <View style={styles.center}><ActivityIndicator color={colors.primary} /><Text style={styles.muted}>正在计算最新进度…</Text></View>;
  if (!dashboard || error) return <View style={styles.center}><Text style={styles.errorTitle}>进度暂时没有加载出来</Text><Text style={styles.muted}>{error}</Text><Button title="重试" variant="secondary" onPress={load} /></View>;

  const completed = dashboard.todayTasks.filter((task) => task.status === 'completed').length;
  const trendGaps = dashboard.gaps.filter((gap) => gap.recentRates.length > 0).slice(0, 4);
  const hasCurrentReview = reviews.some((item) => item.weekStart === thisWeekStart());

  return <Screen>
    <View style={styles.hero}>
      <Text style={styles.kicker}>目标达成指数</Text>
      <Text style={styles.index}>{Math.round(dashboard.goalAchievementIndex)}<Text style={styles.percent}> / 100</Text></Text>
      <Text style={styles.heroCopy}>衡量成绩接近度、任务完成率和连续性，不代表真实录取概率。</Text>
      <View style={styles.bar}><View style={[styles.barFill, { width: `${Math.min(dashboard.goalAchievementIndex, 100)}%` }]} /></View>
      <View style={styles.metrics}>
        <Metric value={dashboard.scoreCloseness} label="成绩接近度" />
        <Metric value={dashboard.taskCompletionRate} label="任务完成率" />
        <Metric value={dashboard.continuity} label="学习连续性" />
      </View>
    </View>

    <View style={styles.actions}>
      <Quick icon="add-circle-outline" label="录入考试" onPress={() => router.push('/exam')} />
      <Quick icon="flag-outline" label="调整目标" onPress={() => router.push('/goal')} />
      <Quick icon="chatbubble-ellipses-outline" label="询问 Tutor" onPress={() => router.push('/tutor')} />
    </View>

    <Text style={styles.section}>目标与差距</Text>
    {!dashboard.goal ? <Empty text="还没有目标分，先设置每一科想达到的水平。" action="设置目标" onPress={() => router.push('/goal')} />
      : dashboard.gaps.length === 0 ? <Empty text="目标已保存。录入考试后，就能计算各科差距。" action="录入考试" onPress={() => router.push('/exam')} />
        : <View style={styles.card}>{dashboard.gaps.map((gap) => <View key={gap.subject} style={styles.gapRow}>
          <View style={[styles.priority, gap.priority === '高' && styles.high]}><Text style={[styles.priorityText, gap.priority === '高' && styles.highText]}>{gap.priority}</Text></View>
          <View style={styles.gapMain}><Text style={styles.taskTitle}>{gap.subject}</Text><Text style={styles.muted}>当前 {gap.currentRate ?? '--'}% · 目标 {gap.targetRate}%</Text></View>
          <Text style={styles.gap}>{gap.gap == null ? '--' : `${gap.gap > 0 ? '+' : ''}${gap.gap}`}</Text>
        </View>)}</View>}

    <View style={styles.sectionHead}><Text style={styles.section}>成绩趋势</Text><Text style={styles.muted}>最近三次 · 得分率</Text></View>
    {trendGaps.length ? <View style={styles.trendList}>{trendGaps.map((gap) => <TrendCard key={gap.subject} subject={gap.subject} rates={gap.recentRates} targetRate={gap.targetRate} />)}</View>
      : <View style={styles.inlineEmpty}><Text style={styles.emptyText}>录入考试并设置各科目标后，这里会显示趋势变化。</Text></View>}

    <View style={styles.sectionHead}><Text style={styles.section}>今日任务</Text><Text style={styles.muted}>{completed}/{dashboard.todayTasks.length} 已完成</Text></View>
    {dashboard.todayTasks.length ? <View style={styles.card}>{dashboard.todayTasks.map((task) => <TaskRow key={task.id} task={task} onPress={() => void openTask(task)} />)}</View>
      : <Empty text="还没有本周计划。系统会根据差距分配每天的学习时间。" action="生成七天计划" onPress={() => void generate()} loading={working} />}

    <View style={styles.sectionHead}><Text style={styles.section}>最近考试</Text><Pressable onPress={() => router.push('/exam')}><Text style={styles.link}>继续录入</Text></Pressable></View>
    {dashboard.recentExams.length ? <View style={styles.card}>{dashboard.recentExams.map((exam) => <View key={exam.id} style={styles.examRow}>
      <View><Text style={styles.taskTitle}>{exam.examName}</Text><Text style={styles.muted}>{exam.examDate} · {exam.subjects.length} 门科目</Text></View>
      <View><Text style={styles.examScore}>{exam.totalScore}</Text><Text style={styles.muted}>{exam.rank ? `第 ${exam.rank} 名` : '暂无位次'}</Text></View>
    </View>)}</View> : <Empty text="至少录入一次考试，连续三次后趋势会更稳定。" action="录入第一次考试" onPress={() => router.push('/exam')} />}

    <View style={styles.sectionHead}><Text style={styles.section}>周复盘记录</Text><Text style={styles.muted}>保留最近 12 周</Text></View>
    {reviews.length ? <View style={styles.reviewList}>{reviews.map((item) => <ReviewCard key={item.id} review={item} />)}</View>
      : <View style={styles.inlineEmpty}><Text style={styles.emptyText}>还没有复盘。完成一些任务后生成第一份本周复盘。</Text></View>}

    {actionNotice ? <Text accessibilityRole="alert" style={styles.notice}>{actionNotice}</Text> : null}
    {actionError ? <Text accessibilityRole="alert" style={styles.actionError}>{actionError}</Text> : null}
    <View style={styles.footerButtons}>
      <Button title={dashboard.weeklyTasks.length ? '重新生成本周计划' : '生成七天计划'} variant="secondary" loading={working} onPress={generate} />
      <Button title={hasCurrentReview ? '更新本周复盘' : '生成本周复盘'} loading={working} onPress={review} />
    </View>

    <Modal visible={Boolean(selectedTask)} transparent animationType="fade" onRequestClose={() => setSelectedTask(undefined)}>
      <View style={styles.modalOverlay}><ScrollView style={styles.modalCard} contentContainerStyle={styles.modalCardContent} keyboardShouldPersistTaps="handled">
        <Text style={styles.modalTitle}>调整{selectedTask?.subject}任务</Text>
        <Text style={styles.modalCopy}>系统给出的是建议任务，请按当天错题和课堂进度修改。</Text>
        <Text style={styles.inputLabel}>知识点</Text>
        <TextInput value={knowledgePoint} onChangeText={setKnowledgePoint} maxLength={120} placeholder="例如：函数单调性" placeholderTextColor="#8B9690" style={styles.modalInput} />
        <Text style={styles.inputLabel}>任务步骤</Text>
        <TextInput value={taskContent} onChangeText={setTaskContent} maxLength={1000} multiline placeholder="写明错题复盘、同类练习和待解决问题" placeholderTextColor="#8B9690" style={[styles.modalInput, styles.contentInput]} />
        <Text style={styles.inputLabel}>计划用时（分钟）</Text>
        <TextInput value={estimatedMinutes} onChangeText={setEstimatedMinutes} keyboardType="number-pad" style={styles.modalInput} />
        <Text style={styles.inputLabel}>实际用时（分钟）</Text>
        <TextInput value={actualMinutes} onChangeText={setActualMinutes} keyboardType="number-pad" style={styles.modalInput} />
        <Text style={styles.inputLabel}>完成结果（选填）</Text>
        <TextInput value={resultNote} onChangeText={setResultNote} multiline placeholder="例如：函数错题 8 道，仍有 2 道需要复盘" placeholderTextColor="#8B9690" style={[styles.modalInput, styles.noteInput]} />
        <View style={styles.modalPrimary}><Button title={selectedTask?.status === 'completed' ? '保存并恢复为待完成' : '保存并记录完成'} loading={working} onPress={() => void saveTask(selectedTask?.status === 'completed' ? 'pending' : 'completed')} /></View>
        <View style={styles.modalButtons}>
          <View style={styles.modalButton}><Button title="取消" variant="ghost" onPress={() => setSelectedTask(undefined)} /></View>
          <View style={styles.modalButton}><Button title="仅保存修改" variant="secondary" loading={working} onPress={() => void saveTask()} /></View>
        </View>
      </ScrollView></View>
    </Modal>
  </Screen>;
}

function Metric({ value, label }: { value: number; label: string }) {
  return <View style={styles.metric}><Text style={styles.metricValue}>{Math.round(value)}%</Text><Text style={styles.metricLabel}>{label}</Text></View>;
}

function Quick({ icon, label, onPress }: { icon: keyof typeof Ionicons.glyphMap; label: string; onPress(): void }) {
  return <Pressable style={styles.quick} onPress={onPress}><Ionicons name={icon} size={20} color={colors.primary} /><Text style={styles.quickText}>{label}</Text></Pressable>;
}

function Empty({ text, action, onPress, loading }: { text: string; action: string; onPress(): void; loading?: boolean }) {
  return <View style={styles.empty}><Text style={styles.emptyText}>{text}</Text><Button title={action} variant="secondary" onPress={onPress} loading={loading} /></View>;
}

function TaskRow({ task, onPress }: { task: StudyTask; onPress(): void }) {
  const done = task.status === 'completed';
  return <Pressable style={styles.taskRow} onPress={onPress}>
    <View style={[styles.check, done && styles.checked]}>{done && <Ionicons name="checkmark" size={16} color={colors.white} />}</View>
    <View style={styles.gapMain}>
      <Text style={[styles.taskTitle, done && styles.done]}>{task.knowledgePoint || task.title}</Text>
      {task.content ? <Text numberOfLines={2} style={styles.taskContent}>{task.content}</Text> : null}
      <Text style={styles.muted}>{task.estimatedMinutes} 分钟 · {task.subject} · 点击可调整</Text>
    </View>
  </Pressable>;
}

function TrendCard({ subject, rates, targetRate }: { subject: string; rates: number[]; targetRate: number }) {
  const chronological = [...rates].reverse();
  const change = chronological.length > 1 ? Math.round((chronological.at(-1)! - chronological[0]!) * 10) / 10 : undefined;
  return <View style={styles.trendCard}>
    <View style={styles.trendHead}>
      <View><Text style={styles.taskTitle}>{subject}</Text><Text style={styles.muted}>目标得分率 {targetRate}%</Text></View>
      <Text style={[styles.trendChange, change != null && change < 0 && styles.trendDown]}>{change == null ? '已建立基线' : `${change >= 0 ? '+' : ''}${change}%`}</Text>
    </View>
    <View style={styles.trendBars}>{chronological.map((rate, index) => <View key={`${subject}-${index}`} style={styles.trendColumn}>
      <View style={styles.trendTrack}><View style={[styles.trendFill, { height: Math.max(8, Math.min(rate, 100) * 0.6) }]} /></View>
      <Text style={styles.trendValue}>{Math.round(rate)}%</Text>
      <Text style={styles.trendLabel}>{index === chronological.length - 1 ? '最近' : `第${index + 1}次`}</Text>
    </View>)}</View>
  </View>;
}

function ReviewCard({ review }: { review: WeeklyReview }) {
  return <View style={styles.reviewCard}>
    <View style={styles.reviewHead}><View><Text style={styles.taskTitle}>{formatWeek(review.weekStart)}起的一周</Text><Text style={styles.muted}>目标达成指数 {Math.round(review.goalAchievementIndex)} / 100</Text></View><Ionicons name="reader-outline" size={21} color={colors.primary} /></View>
    <Text style={styles.reviewSummary}>{review.summary}</Text>
    <View style={styles.reviewMetrics}>
      <ReviewMetric value={`${Math.round(review.taskCompletionRate)}%`} label="完成率" />
      <ReviewMetric value={`${review.studyMinutes}`} label="学习分钟" />
      <ReviewMetric value={`${Math.round(review.continuity)}%`} label="连续性" />
    </View>
  </View>;
}

function ReviewMetric({ value, label }: { value: string; label: string }) {
  return <View style={styles.reviewMetric}><Text style={styles.reviewMetricValue}>{value}</Text><Text style={styles.reviewMetricLabel}>{label}</Text></View>;
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14, padding: 32, backgroundColor: colors.background },
  errorTitle: { color: colors.text, fontWeight: '800', fontSize: 20 },
  muted: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
  hero: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 24, marginBottom: 16 },
  kicker: { color: '#B8CEC4', fontSize: 12, letterSpacing: 1.2 },
  index: { color: colors.white, fontSize: 50, fontWeight: '800', marginTop: 8 },
  percent: { fontSize: 17, color: '#B8CEC4' },
  heroCopy: { color: '#C9D8D1', lineHeight: 20, fontSize: 12, marginTop: 8 },
  bar: { height: 7, borderRadius: 5, backgroundColor: '#345D50', marginVertical: 18 },
  barFill: { height: 7, borderRadius: 5, backgroundColor: colors.accent },
  metrics: { flexDirection: 'row', justifyContent: 'space-between' },
  metric: { flex: 1 },
  metricValue: { color: colors.white, fontWeight: '800', fontSize: 17 },
  metricLabel: { color: '#B8CEC4', fontSize: 10, marginTop: 3 },
  actions: { flexDirection: 'row', gap: 8, marginBottom: 28 },
  quick: { flex: 1, alignItems: 'center', gap: 7, backgroundColor: colors.surface, borderRadius: radius.md, paddingVertical: 14, borderWidth: 1, borderColor: colors.border },
  quickText: { color: colors.text, fontSize: 11, fontWeight: '600' },
  section: { fontSize: 19, fontWeight: '800', color: colors.text, marginBottom: 12 },
  sectionHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 26 },
  link: { color: colors.primary, fontWeight: '700', fontSize: 12 },
  card: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, paddingHorizontal: 16 },
  gapRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  priority: { paddingHorizontal: 8, paddingVertical: 4, backgroundColor: colors.surfaceMuted, borderRadius: radius.pill },
  high: { backgroundColor: '#F8E5DE' },
  priorityText: { fontSize: 10, color: colors.textMuted, fontWeight: '700' },
  highText: { color: '#A44732' },
  gapMain: { flex: 1 },
  taskTitle: { color: colors.text, fontWeight: '700', marginBottom: 3 },
  gap: { color: colors.primary, fontWeight: '800', fontSize: 17 },
  empty: { backgroundColor: colors.surface, borderRadius: radius.md, padding: 18, borderWidth: 1, borderColor: colors.border, gap: 14 },
  inlineEmpty: { backgroundColor: colors.surface, borderRadius: radius.md, padding: 18, borderWidth: 1, borderColor: colors.border },
  emptyText: { color: colors.textMuted, lineHeight: 21 },
  taskRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 15, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  taskContent: { color: colors.textMuted, fontSize: 12, lineHeight: 18, marginBottom: 4 },
  check: { width: 25, height: 25, borderRadius: 9, borderWidth: 1.5, borderColor: colors.border, alignItems: 'center', justifyContent: 'center' },
  checked: { backgroundColor: colors.primary, borderColor: colors.primary },
  done: { textDecorationLine: 'line-through', color: colors.textMuted },
  trendList: { gap: 10 },
  trendCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 16 },
  trendHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  trendChange: { color: colors.primary, backgroundColor: colors.primarySoft, borderRadius: radius.pill, paddingHorizontal: 10, paddingVertical: 5, fontSize: 11, fontWeight: '800' },
  trendDown: { color: '#A44732', backgroundColor: '#F8E5DE' },
  trendBars: { height: 96, flexDirection: 'row', alignItems: 'flex-end', gap: 12, marginTop: 14 },
  trendColumn: { flex: 1, alignItems: 'center' },
  trendTrack: { height: 62, width: '100%', maxWidth: 58, backgroundColor: colors.surfaceMuted, borderRadius: 9, justifyContent: 'flex-end', overflow: 'hidden' },
  trendFill: { width: '100%', backgroundColor: colors.accent, borderRadius: 9 },
  trendValue: { color: colors.text, fontSize: 10, fontWeight: '700', marginTop: 4 },
  trendLabel: { color: colors.textMuted, fontSize: 9, marginTop: 1 },
  examRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 15, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  examScore: { color: colors.primary, fontSize: 18, fontWeight: '800', textAlign: 'right' },
  reviewList: { gap: 10 },
  reviewCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 17 },
  reviewHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  reviewSummary: { color: colors.textMuted, lineHeight: 20, fontSize: 13, marginTop: 12 },
  reviewMetrics: { flexDirection: 'row', marginTop: 15, backgroundColor: colors.background, borderRadius: radius.sm, padding: 11 },
  reviewMetric: { flex: 1 },
  reviewMetricValue: { color: colors.primary, fontWeight: '800', fontSize: 15 },
  reviewMetricLabel: { color: colors.textMuted, fontSize: 9, marginTop: 2 },
  notice: { color: colors.primary, backgroundColor: colors.primarySoft, borderRadius: radius.sm, padding: 12, marginTop: 18, lineHeight: 20 },
  actionError: { color: '#A44732', backgroundColor: '#F8E5DE', borderRadius: radius.sm, padding: 12, marginTop: 18, lineHeight: 20 },
  footerButtons: { gap: 12, marginTop: 28, paddingBottom: 12 },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(18,31,25,0.42)', justifyContent: 'center', padding: 24 },
  modalCard: { backgroundColor: colors.surface, borderRadius: radius.lg, maxHeight: '94%' },
  modalCardContent: { padding: 22 },
  modalTitle: { color: colors.text, fontWeight: '800', fontSize: 21 },
  modalCopy: { color: colors.textMuted, marginTop: 7, marginBottom: 20 },
  inputLabel: { color: colors.text, fontWeight: '600', fontSize: 13, marginBottom: 7 },
  modalInput: { minHeight: 48, borderWidth: 1, borderColor: colors.border, borderRadius: radius.sm, paddingHorizontal: 13, color: colors.text, backgroundColor: colors.background, marginBottom: 16 },
  contentInput: { minHeight: 94, paddingTop: 12, textAlignVertical: 'top' },
  noteInput: { minHeight: 88, paddingTop: 12, textAlignVertical: 'top' },
  modalPrimary: { marginBottom: 8 },
  modalButtons: { flexDirection: 'row', gap: 10 },
  modalButton: { flex: 1 },
});
