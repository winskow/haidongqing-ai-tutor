import { useEffect, useMemo, useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { Field } from '@/components/Field';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import { validateGoalInput } from '@haidongqing/contracts/learning-input-validator';
import { colors, radius } from '@/theme';

const defaultSubjects = ['语文', '数学', '英语', '物理', '历史', '化学', '生物', '政治', '地理'];
const fullScore = (subject: string) => ['语文', '数学', '英语'].includes(subject) ? 150 : 100;
const numberOrUndefined = (value: string) => value.trim() ? Number(value) : undefined;

export default function GoalScreen() {
  const { token, profile, saveProfile } = useAuth();
  const subjects = useMemo(() => Array.from(new Set(['语文', '数学', '英语', ...defaultSubjects.filter((subject) => profile?.subjectCombination?.includes(subject))])).slice(0, 6), [profile?.subjectCombination]);
  const [university, setUniversity] = useState(profile?.targetUniversity || '');
  const [major, setMajor] = useState(profile?.targetMajor || '');
  const [total, setTotal] = useState('');
  const [rank, setRank] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);

  useEffect(() => { if (!token) return; void api.getDashboard(token).then((dashboard) => { const goal = dashboard.goal; if (!goal) return; setUniversity(goal.targetUniversity || ''); setMajor(goal.targetMajor || ''); setTotal(goal.targetTotalScore?.toString() || ''); setRank(goal.targetRank?.toString() || ''); setTargetDate(goal.targetDate || ''); setTargets(Object.fromEntries(goal.subjectTargets.map((item) => [item.subject, item.targetScore.toString()]))); }).catch(() => undefined); }, [token]);
  const submit = async () => {
    if (!token || !profile) return;
    const subjectTargets = subjects.flatMap((subject) => { const value = numberOrUndefined(targets[subject] || ''); return value == null ? [] : [{ subject, targetScore: value, fullScore: fullScore(subject) }]; });
    const nextGoal = { title: university.trim() ? `冲刺${university.trim()}`.slice(0, 100) : '我的升学目标', targetUniversity: university.trim() || undefined, targetMajor: major.trim() || undefined, targetTotalScore: numberOrUndefined(total), targetRank: numberOrUndefined(rank), targetDate: targetDate || undefined, subjectTargets };
    const validationError = validateGoalInput(nextGoal);
    if (validationError) return Alert.alert(validationError);
    setLoading(true);
    try {
      await api.saveGoal(token, nextGoal);
      if (university.trim() !== profile.targetUniversity || major.trim() !== profile.targetMajor) await saveProfile({ ...profile, targetUniversity: university.trim() || undefined, targetMajor: major.trim() || undefined });
      router.replace('/learning');
    } catch (error) { Alert.alert('保存失败', error instanceof Error ? error.message : '请稍后重试'); }
    finally { setLoading(false); }
  };
  return <Screen><Text style={styles.title}>把远目标变成近行动</Text><Text style={styles.caption}>初级版只衡量你是否正在接近目标，不把“目标达成指数”包装成录取概率。</Text><Field label="目标大学" optional value={university} maxLength={100} onChangeText={setUniversity} /><Field label="目标专业" optional value={major} maxLength={100} onChangeText={setMajor} /><View style={styles.split}><View style={styles.half}><Field label="目标总分" optional value={total} onChangeText={setTotal} keyboardType="decimal-pad" /></View><View style={styles.half}><Field label="目标位次" optional value={rank} onChangeText={setRank} keyboardType="number-pad" /></View></View><Field label="目标日期" optional value={targetDate} onChangeText={setTargetDate} placeholder="YYYY-MM-DD" /><Text style={styles.section}>各科目标分</Text>{subjects.map((subject) => <View key={subject} style={styles.targetRow}><View style={styles.subject}><Text style={styles.subjectName}>{subject}</Text><Text style={styles.full}>满分 {fullScore(subject)}</Text></View><View style={styles.targetInput}><Field label="目标分" optional value={targets[subject] || ''} onChangeText={(value) => setTargets((current) => ({ ...current, [subject]: value }))} keyboardType="decimal-pad" /></View></View>)}<Button title="保存目标并分析差距" loading={loading} onPress={submit} /></Screen>;
}
const styles = StyleSheet.create({ title: { fontSize: 28, fontWeight: '800', color: colors.text }, caption: { color: colors.textMuted, lineHeight: 22, marginTop: 8, marginBottom: 26 }, split: { flexDirection: 'row', gap: 12 }, half: { flex: 1 }, section: { fontSize: 18, fontWeight: '800', color: colors.text, marginBottom: 14, marginTop: 8 }, targetRow: { flexDirection: 'row', alignItems: 'center', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 14, marginBottom: 10 }, subject: { flex: 1 }, subjectName: { fontSize: 17, fontWeight: '700', color: colors.text }, full: { fontSize: 12, color: colors.textMuted, marginTop: 4 }, targetInput: { width: 118, marginBottom: -18 } });
