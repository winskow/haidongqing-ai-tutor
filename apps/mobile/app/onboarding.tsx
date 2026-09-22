import { useEffect, useMemo, useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { Field } from '@/components/Field';
import { ChoiceChips } from '@/components/ChoiceChips';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import { validateStudentProfile } from '@haidongqing/contracts/student-profile-validator';
import type { Grade, StudentProfile } from '@/types';
import { colors } from '@/theme';

const numberOrUndefined = (value: string) => value.trim() ? Number(value) : undefined;
const shortProvinceName = (value: string) => value.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '');
export default function OnboardingScreen() {
  const { token, profile, saveProfile } = useAuth();
  const [form, setForm] = useState<Record<string, string>>({ nickname: profile?.nickname || '', grade: profile?.grade || '', province: profile?.province || '', subjectCombination: profile?.subjectCombination || '', currentTotalScore: profile?.currentTotalScore?.toString() || '', rank: profile?.rank?.toString() || '', totalStudents: profile?.totalStudents?.toString() || '', targetUniversity: profile?.targetUniversity || '', targetMajor: profile?.targetMajor || '', dailyStudyMinutes: profile?.dailyStudyMinutes?.toString() || '', weakestSubject: profile?.weakestSubject || '' });
  const [provinceOptions, setProvinceOptions] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const provinceChoices = useMemo(() => ['暂不选择', ...Array.from(new Set([...(form.province ? [shortProvinceName(form.province)] : []), ...provinceOptions]))], [form.province, provinceOptions]);
  useEffect(() => {
    if (!token) return;
    void api.getAdmissionProvinces(token).then((policies) => setProvinceOptions(policies.map((policy) => shortProvinceName(policy.name)))).catch(() => undefined);
  }, [token]);
  const set = (key: string, value: string) => setForm((current) => ({ ...current, [key]: value }));
  const submit = async () => {
    if (!form.nickname?.trim()) return Alert.alert('请告诉 Tutor 该怎么称呼你');
    const next: StudentProfile = { nickname: form.nickname.trim(), grade: form.grade as Grade || undefined, province: form.province?.trim() || undefined, subjectCombination: form.subjectCombination?.trim() || undefined, currentTotalScore: numberOrUndefined(form.currentTotalScore || ''), rank: numberOrUndefined(form.rank || ''), totalStudents: numberOrUndefined(form.totalStudents || ''), targetUniversity: form.targetUniversity?.trim() || undefined, targetMajor: form.targetMajor?.trim() || undefined, dailyStudyMinutes: numberOrUndefined(form.dailyStudyMinutes || ''), weakestSubject: form.weakestSubject?.trim() || undefined };
    const validationError = validateStudentProfile(next);
    if (validationError) return Alert.alert(validationError);
    setLoading(true);
    try { await saveProfile(next); router.replace('/home'); }
    catch (error) { Alert.alert('保存失败', error instanceof Error ? error.message : '请检查网络后重试'); }
    finally { setLoading(false); }
  };
  return <Screen><Text style={styles.lead}>让 Tutor 先认识你</Text><Text style={styles.caption}>信息越完整，建议越贴合。除昵称外都可以暂时跳过。</Text><Field label="姓名 / 昵称" value={form.nickname} maxLength={50} onChangeText={(v) => set('nickname', v)} placeholder="例如：小明" /><View style={styles.group}><Text style={styles.label}>年级（选填）</Text><ChoiceChips values={['高一', '高二', '高三']} selected={form.grade} onChange={(v) => set('grade', v)} /></View><View style={styles.group}><Text style={styles.label}>高考省份（选填）</Text>{provinceOptions.length ? <ChoiceChips values={provinceChoices} selected={form.province ? shortProvinceName(form.province) : '暂不选择'} onChange={(value) => set('province', value === '暂不选择' ? '' : value)} /> : <Text style={styles.helper}>省份列表正在加载；暂时无法加载时可以先跳过。</Text>}</View><Field label="选科" optional value={form.subjectCombination} maxLength={100} onChangeText={(v) => set('subjectCombination', v)} placeholder="例如：物理、化学、生物" /><Field label="当前总成绩" optional value={form.currentTotalScore} onChangeText={(v) => set('currentTotalScore', v)} keyboardType="numeric" /><View style={styles.split}><View style={styles.half}><Field label="年级排名" optional value={form.rank} onChangeText={(v) => set('rank', v)} keyboardType="numeric" /></View><View style={styles.half}><Field label="年级人数" optional value={form.totalStudents} onChangeText={(v) => set('totalStudents', v)} keyboardType="numeric" /></View></View><Field label="目标大学" optional value={form.targetUniversity} maxLength={100} onChangeText={(v) => set('targetUniversity', v)} placeholder="例如：浙江大学" /><Field label="目标专业" optional value={form.targetMajor} maxLength={100} onChangeText={(v) => set('targetMajor', v)} /><Field label="每天可学习时间（分钟）" optional value={form.dailyStudyMinutes} onChangeText={(v) => set('dailyStudyMinutes', v)} keyboardType="numeric" /><Field label="当前最薄弱的科目" optional value={form.weakestSubject} maxLength={50} onChangeText={(v) => set('weakestSubject', v)} /><Button title="保存并进入首页" loading={loading} onPress={submit} /></Screen>;
}
const styles = StyleSheet.create({ lead: { fontSize: 28, color: colors.text, fontWeight: '800', marginTop: 8 }, caption: { color: colors.textMuted, lineHeight: 22, marginTop: 8, marginBottom: 28 }, group: { gap: 10, marginBottom: 20 }, label: { color: colors.text, fontSize: 14, fontWeight: '600' }, helper: { color: colors.textMuted, lineHeight: 20 }, split: { flexDirection: 'row', gap: 12 }, half: { flex: 1 } });
