import { Button, Input, Picker, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useMemo, useState } from 'react';
import type { ExamRecord, StudentProfile } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const allSubjects = ['语文', '数学', '英语', '物理', '历史', '化学', '生物', '政治', '地理'];
const defaultFullScore = (subject: string) => ['语文', '数学', '英语'].includes(subject) ? 150 : 100;
const optionalNumber = (value: string) => value.trim() ? Number(value) : undefined;

export default function ExamPage() {
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [examName, setExamName] = useState('最近一次考试');
  const [examDate, setExamDate] = useState(new Date().toISOString().slice(0, 10));
  const [totalScore, setTotalScore] = useState('');
  const [rank, setRank] = useState('');
  const [totalStudents, setTotalStudents] = useState('');
  const [scores, setScores] = useState<Record<string, string>>({});
  const [recent, setRecent] = useState<ExamRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const subjects = useMemo(() => {
    const chosen = allSubjects.filter((subject) => profile?.subjectCombination?.includes(subject));
    return Array.from(new Set(['语文', '数学', '英语', ...chosen])).slice(0, 6);
  }, [profile?.subjectCombination]);

  useLoad(() => {
    const token = session.getToken();
    if (!token) return;
    void Promise.all([api.getProfile(token), api.listExams(token)])
      .then(([nextProfile, exams]) => { setProfile(nextProfile); setRecent(exams); })
      .catch((reason) => setError(reason instanceof Error ? reason.message : '考试记录加载失败'));
  });

  const submit = async () => {
    const token = session.getToken();
    if (!token) { setError('登录已失效，请重新登录'); return; }
    const subjectScores = subjects.flatMap((subject) => {
      const score = optionalNumber(scores[subject] || '');
      return score == null ? [] : [{ subject, score, fullScore: defaultFullScore(subject) }];
    });
    const explicitTotal = optionalNumber(totalScore);
    const nextRank = optionalNumber(rank);
    const nextTotalStudents = optionalNumber(totalStudents);
    if (!examName.trim()) { setError('请填写考试名称'); return; }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(examDate)) { setError('请选择正确的考试日期'); return; }
    if (!subjectScores.length) { setError('请至少填写一门学科成绩'); return; }
    if (subjectScores.some((item) => !Number.isFinite(item.score) || item.score < 0 || item.score > item.fullScore)) { setError('单科成绩必须在0分和满分之间'); return; }
    if (explicitTotal != null && (!Number.isFinite(explicitTotal) || explicitTotal < 0)) { setError('总分格式不正确'); return; }
    if ((nextRank != null && (!Number.isInteger(nextRank) || nextRank < 1)) || (nextTotalStudents != null && (!Number.isInteger(nextTotalStudents) || nextTotalStudents < 1))) { setError('排名和年级人数必须是正整数'); return; }
    if (nextRank && nextTotalStudents && nextRank > nextTotalStudents) { setError('年级排名不能大于年级人数'); return; }
    setLoading(true); setError('');
    try {
      const created = await api.createExam(token, {
        examName: examName.trim(), examDate,
        totalScore: explicitTotal ?? subjectScores.reduce((sum, item) => sum + item.score, 0),
        rank: nextRank, totalStudents: nextTotalStudents, subjects: subjectScores,
      });
      setRecent((current) => [created, ...current.filter((item) => item.id !== created.id)]);
      await Taro.showToast({ title: '成绩已保存', icon: 'success' });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '成绩保存失败');
    } finally { setLoading(false); }
  };

  return <View className='page'>
    <Text className='eyebrow'>成绩记录</Text>
    <Text className='title'>记录真实考试成绩</Text>
    <Text className='copy'>系统使用最近三次考试分析各科变化。未填写的科目不会被当作零分。</Text>
    <Field label='考试名称' value={examName} onInput={setExamName} />
    <Text className='label'>考试日期</Text>
    <Picker mode='date' value={examDate} end={new Date().toISOString().slice(0, 10)} onChange={(event) => setExamDate(String(event.detail.value))}>
      <View className='picker'>{examDate}<Text>⌄</Text></View>
    </Picker>
    <View className='split'>
      <View className='half'><Field label='总分（可选）' value={totalScore} type='digit' placeholder='自动求和' onInput={setTotalScore} /></View>
      <View className='half'><Field label='年级排名（可选）' value={rank} type='number' onInput={setRank} /></View>
    </View>
    <Field label='年级人数（可选）' value={totalStudents} type='number' onInput={setTotalStudents} />
    <Text className='sectionTitle'>各科成绩</Text>
    {subjects.map((subject) => <View className='scoreRow' key={subject}>
      <View><Text className='subject'>{subject}</Text><Text className='hint'>满分 {defaultFullScore(subject)}</Text></View>
      <Input className='scoreInput' type='digit' value={scores[subject] || ''} placeholder='得分' onInput={(event) => setScores((current) => ({ ...current, [subject]: event.detail.value }))} />
    </View>)}
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={loading} onClick={submit}>保存考试记录</Button>
    {recent.length ? <View className='recent'><Text className='sectionTitle'>最近记录</Text>{recent.slice(0, 3).map((exam) => <View className='recentItem' key={exam.id}><View><Text className='recentName'>{exam.examName}</Text><Text className='hint'>{exam.examDate} · {exam.subjects.length}门科目</Text></View><Text className='recentScore'>{exam.totalScore}分</Text></View>)}</View> : null}
  </View>;
}

function Field({ label, value, placeholder, type = 'text', onInput }: { label: string; value: string; placeholder?: string; type?: 'text' | 'number' | 'digit'; onInput(value: string): void }) {
  return <View className='field'><Text className='label'>{label}</Text><Input className='input' type={type} value={value} placeholder={placeholder} onInput={(event) => onInput(event.detail.value)} /></View>;
}
