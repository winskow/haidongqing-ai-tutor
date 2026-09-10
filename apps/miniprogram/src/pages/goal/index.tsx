import { Button, Input, Picker, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useMemo, useState } from 'react';
import type { StudentProfile } from '@haidongqing/contracts';
import { api, ApiError } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const allSubjects = ['语文', '数学', '英语', '物理', '历史', '化学', '生物', '政治', '地理'];
const fullScore = (subject: string) => ['语文', '数学', '英语'].includes(subject) ? 150 : 100;
const optionalNumber = (value: string) => value.trim() ? Number(value) : undefined;

export default function GoalPage() {
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [university, setUniversity] = useState('');
  const [major, setMajor] = useState('');
  const [totalScore, setTotalScore] = useState('');
  const [targetRank, setTargetRank] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const subjects = useMemo(() => {
    const chosen = allSubjects.filter((subject) => profile?.subjectCombination?.includes(subject));
    return Array.from(new Set(['语文', '数学', '英语', ...chosen])).slice(0, 6);
  }, [profile?.subjectCombination]);

  useLoad(() => {
    const token = session.getToken();
    if (!token) return;
    void api.getProfile(token).then(async (nextProfile) => {
      setProfile(nextProfile);
      setUniversity(nextProfile.targetUniversity || ''); setMajor(nextProfile.targetMajor || '');
      try {
        const goal = await api.getGoal(token);
        setUniversity(goal.targetUniversity || ''); setMajor(goal.targetMajor || '');
        setTotalScore(goal.targetTotalScore?.toString() || ''); setTargetRank(goal.targetRank?.toString() || '');
        setTargetDate(goal.targetDate || '');
        setTargets(Object.fromEntries(goal.subjectTargets.map((item) => [item.subject, item.targetScore.toString()])));
      } catch (reason) {
        if (!(reason instanceof ApiError && reason.status === 404)) throw reason;
      }
    }).catch((reason) => setError(reason instanceof Error ? reason.message : '目标加载失败'));
  });

  const submit = async () => {
    const token = session.getToken();
    if (!token || !profile) { setError('学习档案或登录状态已失效'); return; }
    const subjectTargets = subjects.flatMap((subject) => {
      const score = optionalNumber(targets[subject] || '');
      return score == null ? [] : [{ subject, targetScore: score, fullScore: fullScore(subject) }];
    });
    const total = optionalNumber(totalScore);
    const rank = optionalNumber(targetRank);
    if (!subjectTargets.length) { setError('请至少设置一门学科目标分'); return; }
    if (subjectTargets.some((item) => !Number.isFinite(item.targetScore) || item.targetScore < 0 || item.targetScore > item.fullScore)) { setError('目标分必须在0分和满分之间'); return; }
    if (total != null && (!Number.isFinite(total) || total < 0)) { setError('目标总分格式不正确'); return; }
    if (rank != null && (!Number.isInteger(rank) || rank < 1)) { setError('目标位次必须是正整数'); return; }
    setLoading(true); setError('');
    try {
      await api.saveGoal(token, {
        title: university.trim() ? `冲刺${university.trim()}` : '我的升学目标',
        targetUniversity: university.trim() || undefined, targetMajor: major.trim() || undefined,
        targetTotalScore: total, targetRank: rank, targetDate: targetDate || undefined, subjectTargets,
      });
      if (university.trim() !== profile.targetUniversity || major.trim() !== profile.targetMajor) {
        const nextProfile = { ...profile, targetUniversity: university.trim() || undefined, targetMajor: major.trim() || undefined };
        await api.saveProfile(token, nextProfile); setProfile(nextProfile);
      }
      await Taro.showToast({ title: '目标已保存', icon: 'success' });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '目标保存失败');
    } finally { setLoading(false); }
  };

  return <View className='page'>
    <Text className='eyebrow'>升学目标</Text>
    <Text className='title'>把远目标变成近行动</Text>
    <Text className='copy'>目标指数只衡量学习进度，不代表录取概率。各科目标将用于生成七天学习计划。</Text>
    <Field label='目标大学（可选）' value={university} onInput={setUniversity} />
    <Field label='目标专业（可选）' value={major} onInput={setMajor} />
    <View className='split'>
      <View className='half'><Field label='目标总分（可选）' value={totalScore} type='digit' onInput={setTotalScore} /></View>
      <View className='half'><Field label='目标位次（可选）' value={targetRank} type='number' onInput={setTargetRank} /></View>
    </View>
    <Text className='label'>目标日期（可选）</Text>
    <Picker mode='date' value={targetDate || new Date().toISOString().slice(0, 10)} start={new Date().toISOString().slice(0, 10)} onChange={(event) => setTargetDate(String(event.detail.value))}>
      <View className='picker'>{targetDate || '选择日期'}<Text>⌄</Text></View>
    </Picker>
    <Text className='sectionTitle'>各科目标分</Text>
    {subjects.map((subject) => <View className='scoreRow' key={subject}>
      <View><Text className='subject'>{subject}</Text><Text className='hint'>满分 {fullScore(subject)}</Text></View>
      <Input className='scoreInput' type='digit' value={targets[subject] || ''} placeholder='目标分' onInput={(event) => setTargets((current) => ({ ...current, [subject]: event.detail.value }))} />
    </View>)}
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={loading} onClick={submit}>保存升学目标</Button>
  </View>;
}

function Field({ label, value, type = 'text', onInput }: { label: string; value: string; type?: 'text' | 'number' | 'digit'; onInput(value: string): void }) {
  return <View className='field'><Text className='label'>{label}</Text><Input className='input' type={type} value={value} onInput={(event) => onInput(event.detail.value)} /></View>;
}
