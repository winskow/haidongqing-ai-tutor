import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { LearningDashboard, StudyTask } from '@/types';
import { colors, radius } from '@/theme';

export default function LearningScreen() {
  const { token } = useAuth();
  const [dashboard, setDashboard] = useState<LearningDashboard>();
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string>();
  const [selectedTask, setSelectedTask] = useState<StudyTask>();
  const [actualMinutes, setActualMinutes] = useState('');
  const [resultNote, setResultNote] = useState('');
  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError(undefined);
    try { setDashboard(await api.getDashboard(token)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '加载失败'); }
    finally { setLoading(false); }
  }, [token]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const generate = async () => {
    if (!token) return;
    setWorking(true);
    try { await api.generatePlan(token); await load(); }
    catch (reason) { Alert.alert('暂时不能生成计划', reason instanceof Error ? reason.message : '请稍后重试'); }
    finally { setWorking(false); }
  };
  const openTask = async (task: StudyTask) => {
    if (!token) return;
    if (task.status === 'completed') {
      try { await api.updateTask(token, task.id, 'pending'); await load(); }
      catch (reason) { Alert.alert('更新失败', reason instanceof Error ? reason.message : '请稍后重试'); }
      return;
    }
    setSelectedTask(task); setActualMinutes(task.estimatedMinutes.toString()); setResultNote('');
  };
  const completeTask = async () => {
    if (!token || !selectedTask) return;
    const minutes = Number(actualMinutes);
    if (!Number.isFinite(minutes) || minutes < 0) return Alert.alert('请填写正确的实际用时');
    setWorking(true);
    try { await api.updateTask(token, selectedTask.id, 'completed', minutes, resultNote.trim() || undefined); setSelectedTask(undefined); await load(); }
    catch (reason) { Alert.alert('更新失败', reason instanceof Error ? reason.message : '请稍后重试'); }
    finally { setWorking(false); }
  };
  const review = async () => {
    if (!token) return;
    setWorking(true);
    try { const value = await api.createReview(token); Alert.alert(`目标达成指数 ${value.goalAchievementIndex}`, value.summary); }
    catch (reason) { Alert.alert('复盘失败', reason instanceof Error ? reason.message : '请稍后重试'); }
    finally { setWorking(false); }
  };

  if (loading) return <View style={styles.center}><ActivityIndicator color={colors.primary} /><Text style={styles.muted}>正在计算最新进度…</Text></View>;
  if (!dashboard || error) return <View style={styles.center}><Text style={styles.errorTitle}>进度暂时没有加载出来</Text><Text style={styles.muted}>{error}</Text><Button title="重试" variant="secondary" onPress={load} /></View>;
  const completed = dashboard.todayTasks.filter((task) => task.status === 'completed').length;
  return <Screen><View style={styles.hero}><Text style={styles.kicker}>目标达成指数</Text><Text style={styles.index}>{Math.round(dashboard.goalAchievementIndex)}<Text style={styles.percent}> / 100</Text></Text><Text style={styles.heroCopy}>衡量成绩接近度、任务完成率和连续性，不代表真实录取概率。</Text><View style={styles.bar}><View style={[styles.barFill, { width: `${Math.min(dashboard.goalAchievementIndex, 100)}%` }]} /></View><View style={styles.metrics}><Metric value={dashboard.scoreCloseness} label="成绩接近度" /><Metric value={dashboard.taskCompletionRate} label="任务完成率" /><Metric value={dashboard.continuity} label="学习连续性" /></View></View><View style={styles.actions}><Quick icon="add-circle-outline" label="录入考试" onPress={() => router.push('/exam')} /><Quick icon="flag-outline" label="调整目标" onPress={() => router.push('/goal')} /><Quick icon="chatbubble-ellipses-outline" label="询问 Tutor" onPress={() => router.push('/tutor')} /></View><Text style={styles.section}>目标与差距</Text>{!dashboard.goal ? <Empty text="还没有目标分，先设置每一科想达到的水平。" action="设置目标" onPress={() => router.push('/goal')} /> : dashboard.gaps.length === 0 ? <Empty text="目标已保存。录入考试后，就能计算各科差距。" action="录入考试" onPress={() => router.push('/exam')} /> : <View style={styles.card}>{dashboard.gaps.map((gap) => <View key={gap.subject} style={styles.gapRow}><View style={[styles.priority, gap.priority === '高' && styles.high]}><Text style={[styles.priorityText, gap.priority === '高' && styles.highText]}>{gap.priority}</Text></View><View style={styles.gapMain}><Text style={styles.taskTitle}>{gap.subject}</Text><Text style={styles.muted}>当前 {gap.currentRate ?? '--'}% · 目标 {gap.targetRate}%</Text></View><Text style={styles.gap}>{gap.gap == null ? '--' : `${gap.gap > 0 ? '+' : ''}${gap.gap}`}</Text></View>)}</View>}<View style={styles.sectionHead}><Text style={styles.section}>今日任务</Text><Text style={styles.muted}>{completed}/{dashboard.todayTasks.length} 已完成</Text></View>{dashboard.todayTasks.length ? <View style={styles.card}>{dashboard.todayTasks.map((task) => <TaskRow key={task.id} task={task} onPress={() => void openTask(task)} />)}</View> : <Empty text="还没有本周计划。系统会根据差距分配每天的学习时间。" action="生成七天计划" onPress={() => void generate()} loading={working} />}<View style={styles.sectionHead}><Text style={styles.section}>最近考试</Text><Pressable onPress={() => router.push('/exam')}><Text style={styles.link}>继续录入</Text></Pressable></View>{dashboard.recentExams.length ? <View style={styles.card}>{dashboard.recentExams.map((exam) => <View key={exam.id} style={styles.examRow}><View><Text style={styles.taskTitle}>{exam.examName}</Text><Text style={styles.muted}>{exam.examDate} · {exam.subjects.length} 门科目</Text></View><View><Text style={styles.examScore}>{exam.totalScore}</Text><Text style={styles.muted}>{exam.rank ? `第 ${exam.rank} 名` : '暂无位次'}</Text></View></View>)}</View> : <Empty text="至少录入一次考试，连续三次后趋势会更稳定。" action="录入第一次考试" onPress={() => router.push('/exam')} />}<View style={styles.footerButtons}><Button title={dashboard.weeklyTasks.length ? '重新生成本周计划' : '生成七天计划'} variant="secondary" loading={working} onPress={generate} /><Button title="生成本周复盘" loading={working} onPress={review} /></View><Modal visible={Boolean(selectedTask)} transparent animationType="fade" onRequestClose={() => setSelectedTask(undefined)}><View style={styles.modalOverlay}><View style={styles.modalCard}><Text style={styles.modalTitle}>完成{selectedTask?.subject}任务</Text><Text style={styles.modalCopy}>{selectedTask?.title}</Text><Text style={styles.inputLabel}>实际用时（分钟）</Text><TextInput value={actualMinutes} onChangeText={setActualMinutes} keyboardType="number-pad" style={styles.modalInput} /><Text style={styles.inputLabel}>完成结果（选填）</Text><TextInput value={resultNote} onChangeText={setResultNote} multiline placeholder="例如：函数错题 8 道，仍有 2 道需要复盘" placeholderTextColor="#8B9690" style={[styles.modalInput, styles.noteInput]} /><View style={styles.modalButtons}><View style={styles.modalButton}><Button title="取消" variant="ghost" onPress={() => setSelectedTask(undefined)} /></View><View style={styles.modalButton}><Button title="记录完成" loading={working} onPress={completeTask} /></View></View></View></View></Modal></Screen>;
}

function Metric({ value, label }: { value: number; label: string }) { return <View style={styles.metric}><Text style={styles.metricValue}>{Math.round(value)}%</Text><Text style={styles.metricLabel}>{label}</Text></View>; }
function Quick({ icon, label, onPress }: { icon: keyof typeof Ionicons.glyphMap; label: string; onPress(): void }) { return <Pressable style={styles.quick} onPress={onPress}><Ionicons name={icon} size={20} color={colors.primary} /><Text style={styles.quickText}>{label}</Text></Pressable>; }
function Empty({ text, action, onPress, loading }: { text: string; action: string; onPress(): void; loading?: boolean }) { return <View style={styles.empty}><Text style={styles.emptyText}>{text}</Text><Button title={action} variant="secondary" onPress={onPress} loading={loading} /></View>; }
function TaskRow({ task, onPress }: { task: StudyTask; onPress(): void }) { const done = task.status === 'completed'; return <Pressable style={styles.taskRow} onPress={onPress}><View style={[styles.check, done && styles.checked]}>{done && <Ionicons name="checkmark" size={16} color={colors.white} />}</View><View style={styles.gapMain}><Text style={[styles.taskTitle, done && styles.done]}>{task.title}</Text><Text style={styles.muted}>{task.estimatedMinutes} 分钟 · {task.subject}</Text></View></Pressable>; }
const styles = StyleSheet.create({ center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14, padding: 32, backgroundColor: colors.background }, errorTitle: { color: colors.text, fontWeight: '800', fontSize: 20 }, muted: { color: colors.textMuted, fontSize: 12, lineHeight: 18 }, hero: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 24, marginBottom: 16 }, kicker: { color: '#B8CEC4', fontSize: 12, letterSpacing: 1.2 }, index: { color: colors.white, fontSize: 50, fontWeight: '800', marginTop: 8 }, percent: { fontSize: 17, color: '#B8CEC4' }, heroCopy: { color: '#C9D8D1', lineHeight: 20, fontSize: 12, marginTop: 8 }, bar: { height: 7, borderRadius: 5, backgroundColor: '#345D50', marginVertical: 18 }, barFill: { height: 7, borderRadius: 5, backgroundColor: colors.accent }, metrics: { flexDirection: 'row', justifyContent: 'space-between' }, metric: { flex: 1 }, metricValue: { color: colors.white, fontWeight: '800', fontSize: 17 }, metricLabel: { color: '#B8CEC4', fontSize: 10, marginTop: 3 }, actions: { flexDirection: 'row', gap: 8, marginBottom: 28 }, quick: { flex: 1, alignItems: 'center', gap: 7, backgroundColor: colors.surface, borderRadius: radius.md, paddingVertical: 14, borderWidth: 1, borderColor: colors.border }, quickText: { color: colors.text, fontSize: 11, fontWeight: '600' }, section: { fontSize: 19, fontWeight: '800', color: colors.text, marginBottom: 12 }, sectionHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 26 }, link: { color: colors.primary, fontWeight: '700', fontSize: 12 }, card: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, paddingHorizontal: 16 }, gapRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border }, priority: { paddingHorizontal: 8, paddingVertical: 4, backgroundColor: colors.surfaceMuted, borderRadius: radius.pill }, high: { backgroundColor: '#F8E5DE' }, priorityText: { fontSize: 10, color: colors.textMuted, fontWeight: '700' }, highText: { color: '#A44732' }, gapMain: { flex: 1 }, taskTitle: { color: colors.text, fontWeight: '700', marginBottom: 3 }, gap: { color: colors.primary, fontWeight: '800', fontSize: 17 }, empty: { backgroundColor: colors.surface, borderRadius: radius.md, padding: 18, borderWidth: 1, borderColor: colors.border, gap: 14 }, emptyText: { color: colors.textMuted, lineHeight: 21 }, taskRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 15, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border }, check: { width: 25, height: 25, borderRadius: 9, borderWidth: 1.5, borderColor: colors.border, alignItems: 'center', justifyContent: 'center' }, checked: { backgroundColor: colors.primary, borderColor: colors.primary }, done: { textDecorationLine: 'line-through', color: colors.textMuted }, examRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 15, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border }, examScore: { color: colors.primary, fontSize: 18, fontWeight: '800', textAlign: 'right' }, footerButtons: { gap: 12, marginTop: 28, paddingBottom: 12 }, modalOverlay: { flex: 1, backgroundColor: 'rgba(18,31,25,0.42)', justifyContent: 'center', padding: 24 }, modalCard: { backgroundColor: colors.surface, borderRadius: radius.lg, padding: 22 }, modalTitle: { color: colors.text, fontWeight: '800', fontSize: 21 }, modalCopy: { color: colors.textMuted, marginTop: 7, marginBottom: 20 }, inputLabel: { color: colors.text, fontWeight: '600', fontSize: 13, marginBottom: 7 }, modalInput: { minHeight: 48, borderWidth: 1, borderColor: colors.border, borderRadius: radius.sm, paddingHorizontal: 13, color: colors.text, backgroundColor: colors.background, marginBottom: 16 }, noteInput: { minHeight: 88, paddingTop: 12, textAlignVertical: 'top' }, modalButtons: { flexDirection: 'row', gap: 10 }, modalButton: { flex: 1 } });
