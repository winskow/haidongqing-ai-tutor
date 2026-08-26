import { useEffect, useMemo, useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { Field } from '@/components/Field';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import type { ExamRecord } from '@/types';
import { colors, radius } from '@/theme';

const allSubjects = ['语文', '数学', '英语', '物理', '历史', '化学', '生物', '政治', '地理'];
const defaultFullScore = (subject: string) => ['语文', '数学', '英语'].includes(subject) ? 150 : 100;
const asNumber = (value: string) => value.trim() ? Number(value) : undefined;

export default function ExamScreen() {
  const { token, profile } = useAuth();
  const selectedSubjects = useMemo(() => {
    const chosen = allSubjects.filter((subject) => profile?.subjectCombination?.includes(subject));
    return Array.from(new Set(['语文', '数学', '英语', ...chosen])).slice(0, 6);
  }, [profile?.subjectCombination]);
  const [examName, setExamName] = useState('最近一次考试');
  const [examDate, setExamDate] = useState(new Date().toISOString().slice(0, 10));
  const [totalScore, setTotalScore] = useState('');
  const [rank, setRank] = useState('');
  const [totalStudents, setTotalStudents] = useState('');
  const [scores, setScores] = useState<Record<string, string>>({});
  const [recent, setRecent] = useState<ExamRecord[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => { if (token) void api.listExams(token).then(setRecent).catch(() => undefined); }, [token]);
  const submit = async () => {
    if (!token) return;
    const subjects = selectedSubjects.flatMap((subject) => {
      const score = asNumber(scores[subject] || '');
      return score == null ? [] : [{ subject, score, fullScore: defaultFullScore(subject) }];
    });
    if (!examName.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(examDate)) return Alert.alert('请填写考试名称和正确日期');
    if (!subjects.length) return Alert.alert('请至少填写一门学科成绩');
    if (subjects.some((item) => item.score > item.fullScore)) return Alert.alert('单科成绩不能超过满分');
    const computedTotal = subjects.reduce((sum, item) => sum + item.score, 0);
    setLoading(true);
    try {
      await api.createExam(token, { examName: examName.trim(), examDate, totalScore: asNumber(totalScore) ?? computedTotal, rank: asNumber(rank), totalStudents: asNumber(totalStudents), subjects });
      Alert.alert('已保存', '成绩已经进入目标差距分析。', [{ text: '查看目标进度', onPress: () => router.replace('/learning') }]);
    } catch (error) { Alert.alert('保存失败', error instanceof Error ? error.message : '请稍后重试'); }
    finally { setLoading(false); }
  };

  return <Screen><Text style={styles.title}>记录真实成绩</Text><Text style={styles.caption}>系统会使用最近三次考试的加权得分率计算当前水平。</Text><Field label="考试名称" value={examName} onChangeText={setExamName} /><Field label="考试日期" value={examDate} onChangeText={setExamDate} placeholder="YYYY-MM-DD" /><View style={styles.split}><View style={styles.half}><Field label="总分" optional value={totalScore} onChangeText={setTotalScore} keyboardType="decimal-pad" placeholder="默认按已填科目求和" /></View><View style={styles.half}><Field label="年级排名" optional value={rank} onChangeText={setRank} keyboardType="number-pad" /></View></View><Field label="年级人数" optional value={totalStudents} onChangeText={setTotalStudents} keyboardType="number-pad" /><Text style={styles.section}>各科成绩</Text>{selectedSubjects.map((subject) => <View key={subject} style={styles.scoreRow}><View style={styles.subject}><Text style={styles.subjectName}>{subject}</Text><Text style={styles.full}>满分 {defaultFullScore(subject)}</Text></View><View style={styles.scoreInput}><Field label="得分" optional value={scores[subject] || ''} onChangeText={(value) => setScores((current) => ({ ...current, [subject]: value }))} keyboardType="decimal-pad" /></View></View>)}<Button title="保存考试记录" loading={loading} onPress={submit} />{recent.length > 0 && <View style={styles.recent}><Text style={styles.section}>最近记录</Text>{recent.slice(0, 3).map((exam) => <View key={exam.id} style={styles.exam}><View><Text style={styles.examName}>{exam.examName}</Text><Text style={styles.full}>{exam.examDate} · {exam.subjects.length} 门科目</Text></View><Text style={styles.examScore}>{exam.totalScore} 分</Text></View>)}</View>}</Screen>;
}
const styles = StyleSheet.create({ title: { fontSize: 28, fontWeight: '800', color: colors.text }, caption: { color: colors.textMuted, lineHeight: 22, marginTop: 8, marginBottom: 26 }, split: { flexDirection: 'row', gap: 12 }, half: { flex: 1 }, section: { fontSize: 18, fontWeight: '800', color: colors.text, marginBottom: 14, marginTop: 8 }, scoreRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 14, marginBottom: 10 }, subject: { flex: 1 }, subjectName: { fontSize: 17, fontWeight: '700', color: colors.text }, full: { fontSize: 12, color: colors.textMuted, marginTop: 4 }, scoreInput: { width: 118, marginBottom: -18 }, recent: { marginTop: 30 }, exam: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.md, padding: 16, marginBottom: 10 }, examName: { color: colors.text, fontWeight: '700' }, examScore: { color: colors.primary, fontWeight: '800', fontSize: 18 } });
